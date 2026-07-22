from datetime import date

import pytest
from rest_framework.test import APIClient

from extraction.annotations import AnnotationMap
from extraction.models import ExtractedOrder
from extraction.payloads import build_extraction_payload, storage_subset
from extraction.pipeline import ExtractionResult
from extraction.schemas import (
    ConfidenceField,
    CurrencyField,
    LineItem,
    LLMExtraction,
    OrderHeader,
    UnitField,
)
from extraction.telemetry import StageMetrics

REFERENCE_DATE = date(2026, 7, 16)


@pytest.fixture
def api_client():
    return APIClient()


def make_field(value="X", confidence=0.9, assumption=None, source_quote=None, cls=ConfidenceField):
    """A scored field. source_quote defaults to the value so grounding checks pass."""
    return cls(
        value=value,
        source_quote=source_quote if source_quote is not None else value,
        assumption=assumption,
        confidence=confidence,
    )


def make_currency(value="USD", confidence=0.92, assumption=None, source_quote="Currency: USD"):
    return CurrencyField(
        value=value, source_quote=source_quote, assumption=assumption, confidence=confidence
    )


def make_unit(value="EA", confidence=0.9, assumption=None, source_quote="Unit: EA"):
    return UnitField(
        value=value, source_quote=source_quote, assumption=assumption, confidence=confidence
    )


def make_stage_metrics(stage="validation", model="test-model", ok=True):
    return StageMetrics(stage=stage, model=model, latency_ms=42, ok=ok, attempts=1)


@pytest.fixture
def sample_llm_extraction():
    """A fully valid, high-confidence LLMExtraction — what a clean extraction looks like."""
    return LLMExtraction(
        order_header=OrderHeader(
            customer_name=make_field("Acme Corp", 0.95),
            po_number=make_field("PO-12345", 0.97),
            requested_ship_to=make_field("123 Main St, Springfield", 0.9),
            order_date=make_field("2026-07-14", 0.95),
            currency=make_currency(),
        ),
        line_items=[
            LineItem(
                line_no=1,
                sku=make_field("SKU-001", 0.96),
                description=make_field("Widget, large", 0.9),
                quantity=make_field("10", 0.95),
                unit=make_unit(),
                requested_delivery_date=make_field("2026-08-01", 0.88),
                customer_ref=make_field("REF-1", 0.85),
            )
        ],
        overall_confidence=0.91,
    )


@pytest.fixture
def sample_low_confidence_extraction():
    """One low-confidence header field, one line-item field carrying an assumption
    (but confidence >= red threshold) — exercises both needs_review triggers."""
    return LLMExtraction(
        order_header=OrderHeader(
            customer_name=make_field("Acme Corp", 0.95),
            po_number=make_field(None, 0.3),  # below RED_THRESHOLD
            requested_ship_to=make_field("123 Main St", 0.9),
            order_date=make_field("2026-07-14", 0.95),
            currency=make_currency(),
        ),
        line_items=[
            LineItem(
                line_no=1,
                sku=make_field(None, 0.25),  # below RED_THRESHOLD
                description=make_field("Widget", 0.9),
                quantity=make_field("10", 0.95),
                unit=make_unit(),
                requested_delivery_date=make_field(
                    "2026-08-01", 0.8, assumption="Resolved from 'next Tuesday'."
                ),  # amber but has an assumption
                customer_ref=make_field("REF-1", 0.85),
            )
        ],
        overall_confidence=0.7,
    )


def make_result(extraction, warnings=None, draft_available=True):
    """Wraps an LLMExtraction in the ExtractionResult the pipeline returns."""
    return ExtractionResult(
        extraction=extraction,
        annotations=AnnotationMap(),
        stage_metrics=[make_stage_metrics("draft", "draft-model"), make_stage_metrics()],
        warnings=warnings or [],
        reference_date=REFERENCE_DATE,
        draft_available=draft_available,
    )


@pytest.fixture
def sample_result(sample_llm_extraction):
    return make_result(sample_llm_extraction)


@pytest.fixture
def low_confidence_result(sample_low_confidence_extraction):
    return make_result(sample_low_confidence_extraction)


@pytest.fixture
def stored_order(db, sample_llm_extraction):
    """A persisted ExtractedOrder — the authority a push is validated against."""
    payload = build_extraction_payload(make_result(sample_llm_extraction))
    return ExtractedOrder.objects.create(
        raw_email="Subject: PO-12345 ...",
        extracted_json=storage_subset(payload),
        model_used="draft:test+validation:test",
        reference_date=REFERENCE_DATE,
    )


def push_payload_from(order, **overrides):
    """Builds a push submission from a stored extraction — values only.

    Mirrors what the frontend posts: confidence and edited flags are never sent,
    because extraction/validators.py re-derives them from storage.
    """
    stored = order.extracted_json
    payload = {
        "extraction_id": order.id,
        "order_header": {
            name: {"value": field["value"]} for name, field in stored["order_header"].items()
        },
        "line_items": [
            {
                "line_no": item["line_no"],
                **{
                    name: {"value": field["value"]}
                    for name, field in item.items()
                    if name != "line_no"
                },
            }
            for item in stored["line_items"]
        ],
    }
    payload.update(overrides)
    return payload


@pytest.fixture
def valid_push_payload(stored_order):
    """A push payload that should pass validate_push_payload cleanly."""
    return push_payload_from(stored_order)
