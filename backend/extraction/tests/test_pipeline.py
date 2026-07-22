from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from extraction import groq_client, pipeline
from extraction.openai_client import ExtractionError
from extraction.schemas import DraftLineItem, DraftOrder

from .conftest import make_stage_metrics

DRAFT = DraftOrder(po_number="PO-1")


def _patch_stages(draft=DRAFT, extraction=None, validate_side_effect=None):
    """Patches both providers; returns the two mocks as a context manager pair."""
    validate_kwargs = (
        {"side_effect": validate_side_effect}
        if validate_side_effect is not None
        else {"return_value": (extraction, make_stage_metrics())}
    )
    return (
        patch(
            "extraction.pipeline.groq_client.draft_extract",
            return_value=(draft, make_stage_metrics("draft", "draft-model")),
        ),
        patch("extraction.pipeline.openai_client.validate_extraction", **validate_kwargs),
    )


def test_extract_order_passes_groq_draft_into_openai_validation(sample_llm_extraction):
    draft_patch, validate_patch = _patch_stages(extraction=sample_llm_extraction)
    with draft_patch as draft, validate_patch as validate:
        result = pipeline.extract_order("some email text", reference_date=date(2026, 7, 16))

    draft.assert_called_once_with("some email text")
    validate.assert_called_once_with("some email text", DRAFT, date(2026, 7, 16))
    assert result.extraction is sample_llm_extraction
    assert result.reference_date == date(2026, 7, 16)
    assert result.draft_available is True


def test_extract_order_propagates_openai_extraction_error():
    draft_patch, validate_patch = _patch_stages(validate_side_effect=ExtractionError("boom"))
    with draft_patch, validate_patch:
        with pytest.raises(ExtractionError):
            pipeline.extract_order("some email text")


def test_extract_order_records_metrics_for_both_stages(sample_llm_extraction):
    draft_patch, validate_patch = _patch_stages(extraction=sample_llm_extraction)
    with draft_patch, validate_patch:
        result = pipeline.extract_order("some email text")

    assert [metric.stage for metric in result.stage_metrics] == ["draft", "validation"]
    assert "draft:draft-model" in result.models_used
    assert "validation:test-model" in result.models_used


def test_extract_order_marks_draft_unavailable_when_groq_returns_nothing(sample_llm_extraction):
    draft_patch, validate_patch = _patch_stages(draft=None, extraction=sample_llm_extraction)
    with draft_patch, validate_patch:
        result = pipeline.extract_order("some email text")

    assert result.draft_available is False


def test_extract_order_runs_deterministic_checks_over_the_model_output(sample_llm_extraction):
    """The post-LLM checks are wired in, not just importable: a value whose
    quoted evidence is absent from the email must come back demoted."""
    sample_llm_extraction.order_header.po_number.value = "PO-99999"
    sample_llm_extraction.order_header.po_number.source_quote = "PO Number: PO-99999"
    sample_llm_extraction.order_header.po_number.confidence = 0.97

    draft_patch, validate_patch = _patch_stages(draft=None, extraction=sample_llm_extraction)
    with draft_patch, validate_patch:
        result = pipeline.extract_order("An email that never mentions that PO at all.")

    po_number = result.extraction.order_header.po_number
    assert po_number.confidence <= 0.3
    assert result.annotations["order_header.po_number"].grounded == "not_found"
    assert any("source quote not found" in warning for warning in result.warnings)


def test_extract_order_recomputes_overall_confidence_from_field_scores(sample_llm_extraction):
    sample_llm_extraction.overall_confidence = 0.99  # the model's own optimistic claim

    draft_patch, validate_patch = _patch_stages(draft=None, extraction=sample_llm_extraction)
    with draft_patch, validate_patch:
        result = pipeline.extract_order("Acme Corp PO-12345 SKU-001 Widget, large 10 2026-08-01")

    assert result.extraction.overall_confidence != 0.99


# ---------------------------------------------------------------------------
# Draft stage resilience
# ---------------------------------------------------------------------------


def test_draft_extract_survives_underlying_groq_client_error():
    """groq_client.draft_extract must never raise, even if the Groq SDK itself does —
    this is what lets the pipeline proceed on OpenAI alone when Groq is down."""
    broken_client = MagicMock()
    broken_client.chat.completions.create.side_effect = RuntimeError("Groq is down")

    with patch("extraction.groq_client.Groq", return_value=broken_client):
        draft, metrics = groq_client.draft_extract("some email text")

    assert draft is None
    assert metrics.ok is False
    assert metrics.stage == "draft"


def _groq_client_returning(content):
    client = MagicMock()
    client.chat.completions.create.return_value = MagicMock(
        choices=[MagicMock(message=MagicMock(content=content))]
    )
    return client


def test_draft_extract_coerces_unquoted_numbers_into_the_draft_schema():
    """A rough model emits `"quantity": 40`, which the strict schema would
    otherwise reject — losing the whole second opinion over a JSON type."""
    payload = '{"po_number": "PO-1", "line_items": [{"sku": "S-1", "quantity": 40}]}'

    with patch("extraction.groq_client.Groq", return_value=_groq_client_returning(payload)):
        draft, metrics = groq_client.draft_extract("email")

    assert metrics.ok is True
    assert draft.line_items[0].quantity == "40"


def test_draft_extract_discards_a_draft_that_is_not_an_object():
    with patch("extraction.groq_client.Groq", return_value=_groq_client_returning("[1, 2, 3]")):
        draft, metrics = groq_client.draft_extract("email")

    assert draft is None
    assert metrics.ok is False


def test_draft_extract_drops_unusable_line_items_without_losing_the_header():
    payload = '{"po_number": "PO-1", "line_items": ["not an object", {"sku": "S-1"}]}'

    with patch("extraction.groq_client.Groq", return_value=_groq_client_returning(payload)):
        draft, _ = groq_client.draft_extract("email")

    assert draft.po_number == "PO-1"
    assert draft.line_items == [DraftLineItem(sku="S-1")]
