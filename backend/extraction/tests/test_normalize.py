"""The comparison layer the three deterministic checks share."""

from datetime import date

import pytest

from extraction import erp_codes
from extraction.annotations import AnnotationMap
from extraction.normalize import normalize_text, parse_date, parse_quantity, values_match


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("40", 40.0),
        ("40 EA", 40.0),
        ("2.5", 2.5),
        ("1,000", 1000.0),
        ("1.000", 1000.0),  # German thousands
        ("1,5", 1.5),  # German decimal
        ("1,234.56", 1234.56),
        (" 12 ", 12.0),
    ],
)
def test_parse_quantity_reads_the_number_conventions_orders_actually_use(raw, expected):
    assert parse_quantity(raw) == expected


@pytest.mark.parametrize("raw", ["a couple", "", None, "several boxes", "TBD"])
def test_parse_quantity_refuses_to_invent_a_number(raw):
    assert parse_quantity(raw) is None


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("2026-08-01", date(2026, 8, 1)),
        ("01.08.2026", date(2026, 8, 1)),
        ("August 1, 2026", date(2026, 8, 1)),
        ("1 Aug 2026", date(2026, 8, 1)),
    ],
)
def test_parse_date_handles_the_separators_and_word_forms(raw, expected):
    assert parse_date(raw) == expected


@pytest.mark.parametrize("raw", ["KW 32", "next Tuesday", "", None])
def test_parse_date_returns_none_for_unresolved_phrases(raw):
    assert parse_date(raw) is None


@pytest.mark.parametrize(
    "left,right",
    [
        ("40", "40.0"),
        ("2026-08-01", "01.08.2026"),
        ("Acme Corp.", "Acme Corp"),
        ("ACME  corp", "acme corp"),
        (None, None),
    ],
)
def test_values_match_treats_formatting_differences_as_agreement(left, right):
    assert values_match(left, right)


@pytest.mark.parametrize(
    "left,right",
    [
        ("40", "41"),
        ("2026-08-01", "2026-08-02"),
        ("Acme Corp", "Northwind Retail"),
        ("PO-1", None),
    ],
)
def test_values_match_reports_real_differences(left, right):
    assert not values_match(left, right)


def test_normalize_text_folds_composed_and_decomposed_umlauts_together():
    assert normalize_text("Müller") == normalize_text("Müller")


def test_sku_separators_survive_normalization():
    """Stripping "-" would make CMX-1001 and CMX1001 compare equal."""
    assert normalize_text("CMX-1001") != normalize_text("CMX1001")


# ---------------------------------------------------------------------------
# ERP vocabularies
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw,expected",
    [("boxes", "BOX"), ("Each", "EA"), ("Stück", "EA"), ("cases", "CS"), ("EA", "EA"), ("kg", "KG")],
)
def test_normalize_unit_maps_free_text_onto_the_erp_vocabulary(raw, expected):
    assert erp_codes.normalize_unit(raw) == expected


@pytest.mark.parametrize(
    "raw,expected", [("$", "USD"), ("€", "EUR"), ("euro", "EUR"), ("usd", "USD"), ("Yen", "JPY")]
)
def test_normalize_currency_maps_symbols_and_words_onto_iso_codes(raw, expected):
    assert erp_codes.normalize_currency(raw) == expected


@pytest.mark.parametrize("raw", ["widgets", "", None, "zzz"])
def test_normalizers_return_none_rather_than_guessing(raw):
    assert erp_codes.normalize_unit(raw) is None
    assert erp_codes.normalize_currency(raw) is None


def test_check_quantities_flags_a_vague_quantity_during_extraction(sample_llm_extraction):
    """"a couple of boxes" used to be invisible until it failed at push time."""
    field = sample_llm_extraction.line_items[0].quantity
    field.value = "a couple"
    field.confidence = 0.55
    annots = AnnotationMap()

    warnings = erp_codes.check_quantities(sample_llm_extraction, annots)

    assert annots["line_items[0].quantity"].quantity_check == "unparseable"
    assert field.confidence <= erp_codes.UNPARSEABLE_QUANTITY_CAP
    assert field.assumption is not None
    assert warnings


def test_check_quantities_accepts_a_positive_number(sample_llm_extraction):
    annots = AnnotationMap()

    warnings = erp_codes.check_quantities(sample_llm_extraction, annots)

    assert warnings == []
    assert annots["line_items[0].quantity"].quantity_check == "numeric"
    assert sample_llm_extraction.line_items[0].quantity.confidence == 0.95
