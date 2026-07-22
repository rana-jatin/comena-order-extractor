import copy
import re

import pytest

from extraction.models import ERPPush, ExtractedOrder
from extraction.payloads import build_extraction_payload, storage_subset

from .conftest import REFERENCE_DATE, make_result, push_payload_from

pytestmark = pytest.mark.django_db


def _store(extraction):
    payload = build_extraction_payload(make_result(extraction))
    return ExtractedOrder.objects.create(
        raw_email="Subject: PO-12345 ...",
        extracted_json=storage_subset(payload),
        model_used="draft:test+validation:test",
        reference_date=REFERENCE_DATE,
    )


@pytest.fixture
def stored_red_order(sample_llm_extraction):
    """A stored extraction whose PO number is below the red threshold."""
    sample_llm_extraction.order_header.po_number.confidence = 0.3
    return _store(sample_llm_extraction)


@pytest.fixture
def stored_amber_order(sample_llm_extraction):
    sample_llm_extraction.order_header.currency.confidence = 0.75
    return _store(sample_llm_extraction)


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


def test_erp_push_success_returns_erp_order_id_format(api_client, valid_push_payload):
    response = api_client.post("/api/erp/push", valid_push_payload, format="json")

    assert response.status_code == 201
    data = response.json()
    assert re.match(r"^ERP-\d{6}$", data["erp_order_id"])
    assert "pushed_at" in data
    assert ERPPush.objects.count() == 1


def test_erp_push_links_to_its_extraction(api_client, stored_order, valid_push_payload):
    response = api_client.post("/api/erp/push", valid_push_payload, format="json")

    assert response.status_code == 201
    assert ERPPush.objects.get().order_id == stored_order.id


def test_erp_push_persists_the_server_resolved_payload_not_the_submission(
    api_client, stored_order
):
    payload = push_payload_from(stored_order)
    payload["order_header"]["customer_name"]["value"] = "Acme Corporation GmbH"

    response = api_client.post("/api/erp/push", payload, format="json")

    assert response.status_code == 201
    stored_push = ERPPush.objects.get()
    customer = stored_push.payload["order_header"]["customer_name"]
    assert customer["value"] == "Acme Corporation GmbH"
    assert customer["edited"] is True
    assert customer["original_value"] == "Acme Corp"
    # Confidence came from storage, not from the request body.
    assert customer["confidence"] == pytest.approx(0.95)
    assert stored_push.edited_fields == ["order_header.customer_name"]


def test_erp_push_canonicalizes_a_free_text_unit_edit(api_client, stored_order):
    payload = push_payload_from(stored_order)
    payload["line_items"][0]["unit"]["value"] = "boxes"

    response = api_client.post("/api/erp/push", payload, format="json")

    assert response.status_code == 201
    assert ERPPush.objects.get().payload["line_items"][0]["unit"]["value"] == "BOX"


# ---------------------------------------------------------------------------
# Field-level validation
# ---------------------------------------------------------------------------


def test_erp_push_missing_required_header_field_400(api_client, stored_order):
    payload = push_payload_from(stored_order)
    payload["order_header"]["po_number"]["value"] = ""

    response = api_client.post("/api/erp/push", payload, format="json")

    assert response.status_code == 400
    fields = [e["field"] for e in response.json()["errors"]]
    assert "order_header.po_number" in fields


def test_erp_push_invalid_quantity_400(api_client, stored_order):
    payload = push_payload_from(stored_order)
    payload["line_items"][0]["quantity"]["value"] = "a couple"

    response = api_client.post("/api/erp/push", payload, format="json")

    assert response.status_code == 400
    fields = [e["field"] for e in response.json()["errors"]]
    assert "line_items[0].quantity" in fields


def test_erp_push_negative_or_zero_quantity_400(api_client, stored_order):
    payload = push_payload_from(stored_order)
    payload["line_items"][0]["quantity"]["value"] = "0"

    response = api_client.post("/api/erp/push", payload, format="json")

    assert response.status_code == 400
    fields = [e["field"] for e in response.json()["errors"]]
    assert "line_items[0].quantity" in fields


# ---------------------------------------------------------------------------
# The confidence gate
# ---------------------------------------------------------------------------


def test_erp_push_blocked_by_unedited_red_field(api_client, stored_red_order):
    response = api_client.post(
        "/api/erp/push", push_payload_from(stored_red_order), format="json"
    )

    assert response.status_code == 400
    fields = [e["field"] for e in response.json()["errors"]]
    assert "order_header.po_number" in fields


def test_erp_push_allows_a_red_field_whose_value_was_actually_changed(
    api_client, stored_red_order
):
    payload = push_payload_from(stored_red_order)
    payload["order_header"]["po_number"]["value"] = "PO-CORRECTED"

    response = api_client.post("/api/erp/push", payload, format="json")

    assert response.status_code == 201
    assert response.json()["edited_fields"] == ["order_header.po_number"]


def test_erp_push_allows_a_red_field_the_reviewer_explicitly_confirmed(
    api_client, stored_red_order
):
    """A correct-but-low-confidence value needs a way through that isn't
    "retype it identically" — and the affirmation is recorded."""
    payload = push_payload_from(stored_red_order)
    payload["confirmed_fields"] = ["order_header.po_number"]

    response = api_client.post("/api/erp/push", payload, format="json")

    assert response.status_code == 201
    assert response.json()["confirmed_fields"] == ["order_header.po_number"]
    assert response.json()["edited_fields"] == []


def test_erp_push_ignores_client_supplied_confidence_and_edited_flags(
    api_client, stored_red_order
):
    """Regression: the gate used to read `confidence` and `edited` from the
    request, so a caller could assert its own approval and walk straight
    through it without a human ever seeing the field."""
    payload = push_payload_from(stored_red_order)
    payload["order_header"]["po_number"]["confidence"] = 1.0
    payload["order_header"]["po_number"]["edited"] = True

    response = api_client.post("/api/erp/push", payload, format="json")

    assert response.status_code == 400
    fields = [e["field"] for e in response.json()["errors"]]
    assert "order_header.po_number" in fields
    assert ERPPush.objects.count() == 0


def test_erp_push_allows_amber_unedited_field(api_client, stored_amber_order):
    response = api_client.post(
        "/api/erp/push", push_payload_from(stored_amber_order), format="json"
    )

    assert response.status_code == 201


# ---------------------------------------------------------------------------
# Payload / extraction integrity
# ---------------------------------------------------------------------------


def test_erp_push_requires_an_extraction_id(api_client, stored_order):
    payload = push_payload_from(stored_order)
    del payload["extraction_id"]

    response = api_client.post("/api/erp/push", payload, format="json")

    assert response.status_code == 400
    assert ERPPush.objects.count() == 0


def test_erp_push_unknown_extraction_id_400(api_client, stored_order):
    payload = push_payload_from(stored_order)
    payload["extraction_id"] = 999999

    response = api_client.post("/api/erp/push", payload, format="json")

    assert response.status_code == 400
    fields = [e["field"] for e in response.json()["errors"]]
    assert "extraction_id" in fields


def test_erp_push_rejects_line_items_that_were_added_during_review(api_client, stored_order):
    payload = push_payload_from(stored_order)
    payload["line_items"].append(copy.deepcopy(payload["line_items"][0]))

    response = api_client.post("/api/erp/push", payload, format="json")

    assert response.status_code == 400
    fields = [e["field"] for e in response.json()["errors"]]
    assert "line_items" in fields
    assert ERPPush.objects.count() == 0


def test_erp_push_is_idempotent_per_extraction(api_client, valid_push_payload):
    first = api_client.post("/api/erp/push", valid_push_payload, format="json")
    second = api_client.post("/api/erp/push", valid_push_payload, format="json")

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["erp_order_id"] == first.json()["erp_order_id"]
    assert ERPPush.objects.count() == 1
