from datetime import date
from unittest.mock import patch

import pytest

from extraction.models import ExtractedOrder
from extraction.openai_client import (
    ExtractionConfigError,
    ExtractionError,
    ExtractionRefused,
    ExtractionUnavailable,
)

pytestmark = pytest.mark.django_db


def test_extract_success_creates_extracted_order(api_client, sample_result):
    with patch("extraction.views.extract_order", return_value=sample_result) as mocked:
        response = api_client.post(
            "/api/extract", {"email_text": "Subject: PO-12345 ..."}, format="json"
        )

    assert mocked.called
    assert response.status_code == 201
    data = response.json()
    assert data["id"] > 0
    assert data["order_header"]["po_number"]["value"] == "PO-12345"
    assert data["line_items"][0]["sku"]["value"] == "SKU-001"
    assert data["overall_confidence"] == pytest.approx(0.91)
    assert data["needs_review"] == []  # all fields are high confidence in this fixture

    assert ExtractedOrder.objects.count() == 1
    order = ExtractedOrder.objects.get()
    assert order.raw_email == "Subject: PO-12345 ..."
    assert "draft:" in order.model_used and "validation:" in order.model_used


def test_extract_response_carries_evidence_and_annotations(api_client, sample_result):
    with patch("extraction.views.extract_order", return_value=sample_result):
        response = api_client.post("/api/extract", {"email_text": "..."}, format="json")

    po_number = response.json()["order_header"]["po_number"]
    assert po_number["source_quote"] == "PO-12345"
    assert "grounded" in po_number["annotation"]


def test_extract_response_includes_per_stage_telemetry(api_client, sample_result):
    with patch("extraction.views.extract_order", return_value=sample_result):
        response = api_client.post("/api/extract", {"email_text": "..."}, format="json")

    stages = response.json()["stage_metrics"]
    assert [stage["stage"] for stage in stages] == ["draft", "validation"]
    assert all(stage["latency_ms"] >= 0 for stage in stages)
    assert ExtractedOrder.objects.get().stage_metrics[0]["stage"] == "draft"


def test_extract_threads_the_supplied_reference_date_into_the_pipeline(api_client, sample_result):
    with patch("extraction.views.extract_order", return_value=sample_result) as mocked:
        response = api_client.post(
            "/api/extract",
            {"email_text": "Deliver by end of next week", "reference_date": "2026-07-16"},
            format="json",
        )

    assert response.status_code == 201
    assert mocked.call_args.args[1] == date(2026, 7, 16)
    assert ExtractedOrder.objects.get().reference_date == date(2026, 7, 16)


def test_extract_missing_email_text_returns_400(api_client):
    response = api_client.post("/api/extract", {}, format="json")
    assert response.status_code == 400
    assert ExtractedOrder.objects.count() == 0


def test_extract_recomputes_needs_review_server_side(api_client, low_confidence_result):
    with patch("extraction.views.extract_order", return_value=low_confidence_result):
        response = api_client.post(
            "/api/extract", {"email_text": "Some ambiguous order email"}, format="json"
        )

    assert response.status_code == 201
    needs_review = response.json()["needs_review"]
    assert "order_header.po_number" in needs_review  # confidence 0.3 < RED_THRESHOLD
    assert "line_items[0].sku" in needs_review  # confidence 0.25 < RED_THRESHOLD
    assert "line_items[0].requested_delivery_date" in needs_review  # has an assumption
    assert "order_header.customer_name" not in needs_review  # high confidence, no assumption


def test_extract_pipeline_error_returns_502_and_no_row_persisted(api_client):
    with patch("extraction.views.extract_order", side_effect=ExtractionError("boom")):
        response = api_client.post("/api/extract", {"email_text": "Some email"}, format="json")

    assert response.status_code == 502
    assert ExtractedOrder.objects.count() == 0


@pytest.mark.parametrize(
    "exception,expected_status",
    [
        (ExtractionRefused("refused"), 422),
        (ExtractionConfigError("no key"), 500),
        (ExtractionUnavailable("rate limited"), 503),
        (ExtractionError("boom"), 502),
    ],
)
def test_extract_maps_each_failure_kind_to_its_own_status(api_client, exception, expected_status):
    with patch("extraction.views.extract_order", side_effect=exception):
        response = api_client.post("/api/extract", {"email_text": "Some email"}, format="json")

    assert response.status_code == expected_status


def test_extract_error_response_does_not_leak_the_raw_exception(api_client, settings):
    settings.DEBUG = False
    detail = "OpenAI extraction call failed: <internal SDK repr with a key in it>"

    with patch("extraction.views.extract_order", side_effect=ExtractionError(detail)):
        response = api_client.post("/api/extract", {"email_text": "Some email"}, format="json")

    body = response.json()
    assert detail not in body["detail"]
    assert "debug" not in body
