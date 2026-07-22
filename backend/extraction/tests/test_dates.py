"""The calendar arithmetic the prompt used to delegate to the model."""

from datetime import date

import pytest

from extraction import dates
from extraction.annotations import AnnotationMap

REFERENCE = date(2026, 7, 16)  # a Thursday


@pytest.mark.parametrize(
    "phrase,expected",
    [
        ("Liefertermin: KW 32", date(2026, 8, 3)),
        ("KW32", date(2026, 8, 3)),
        ("Kalenderwoche 32", date(2026, 8, 3)),
        ("delivery in calendar week 32", date(2026, 8, 3)),
        ("by end of next week", date(2026, 7, 24)),  # Friday of the following week
        ("end of this week", date(2026, 7, 17)),  # Friday of the current week
        ("next Tuesday", date(2026, 7, 21)),
        ("nächsten Dienstag", date(2026, 7, 21)),
        ("in two weeks", date(2026, 7, 30)),
        ("in 10 days", date(2026, 7, 26)),
        ("next week", date(2026, 7, 20)),  # Monday of the following week
        ("tomorrow", date(2026, 7, 17)),
    ],
)
def test_resolve_phrase_handles_the_relative_forms_the_samples_use(phrase, expected):
    resolved, explanation = dates.resolve_phrase(phrase, REFERENCE)
    assert resolved == expected
    assert explanation


@pytest.mark.parametrize("phrase", ["2026-08-01", "Requested Delivery: 2026-08-05", "", "ASAP"])
def test_resolve_phrase_leaves_explicit_and_unknown_dates_alone(phrase):
    assert dates.resolve_phrase(phrase, REFERENCE) is None


def test_iso_week_rolls_into_next_year_when_it_would_otherwise_be_in_the_past():
    """An order placed in December naming "KW 3" means January, not eleven
    months ago."""
    december = date(2026, 12, 10)
    assert dates.resolve_iso_week(3, december) == date(2027, 1, 18)


def test_iso_week_rejects_a_week_number_that_does_not_exist():
    assert dates.resolve_iso_week(0, REFERENCE) is None
    assert dates.resolve_iso_week(54, REFERENCE) is None


def _extraction_with_delivery(sample_llm_extraction, value, quote):
    field = sample_llm_extraction.line_items[0].requested_delivery_date
    field.value = value
    field.source_quote = quote
    return sample_llm_extraction


def test_apply_overrides_a_date_the_model_got_wrong(sample_llm_extraction):
    extraction = _extraction_with_delivery(sample_llm_extraction, "2026-08-10", "Liefertermin: KW 32")
    annots = AnnotationMap()

    dates.apply(extraction, REFERENCE, annots)

    field = extraction.line_items[0].requested_delivery_date
    assert field.value == "2026-08-03"
    assert field.assumption is not None
    assert annots["line_items[0].requested_delivery_date"].date_check == "corrected"


def test_apply_confirms_a_date_the_model_got_right(sample_llm_extraction):
    extraction = _extraction_with_delivery(sample_llm_extraction, "2026-08-03", "Liefertermin: KW 32")
    annots = AnnotationMap()

    dates.apply(extraction, REFERENCE, annots)

    field = extraction.line_items[0].requested_delivery_date
    assert field.value == "2026-08-03"
    assert annots["line_items[0].requested_delivery_date"].date_check == "verified"


def test_apply_always_leaves_an_assumption_so_a_resolved_date_gets_reviewed(
    sample_llm_extraction,
):
    """A date nobody actually wrote down gets a human look even when the
    arithmetic is certain — compute_needs_review() flags on `assumption`."""
    extraction = _extraction_with_delivery(sample_llm_extraction, "2026-08-03", "KW 32")

    dates.apply(extraction, REFERENCE, AnnotationMap())

    assert extraction.line_items[0].requested_delivery_date.assumption is not None


def test_apply_ignores_fields_that_are_not_dates(sample_llm_extraction):
    sample_llm_extraction.order_header.customer_name.source_quote = "next Tuesday Ltd"
    original = sample_llm_extraction.order_header.customer_name.value

    dates.apply(sample_llm_extraction, REFERENCE, AnnotationMap())

    assert sample_llm_extraction.order_header.customer_name.value == original
