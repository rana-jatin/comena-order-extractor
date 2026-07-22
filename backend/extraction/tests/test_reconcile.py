"""Draft-vs-validation disagreement, the signal the second provider exists to produce."""

from extraction import reconcile
from extraction.annotations import AnnotationMap
from extraction.schemas import DraftLineItem, DraftOrder


def _draft(**overrides):
    base = dict(
        customer_name="Acme Corp",
        po_number="PO-12345",
        requested_ship_to="123 Main St, Springfield",
        order_date="2026-07-14",
        currency="USD",
        line_items=[
            DraftLineItem(
                sku="SKU-001",
                description="Widget, large",
                quantity="10",
                unit="EA",
                requested_delivery_date="2026-08-01",
                customer_ref="REF-1",
            )
        ],
    )
    base.update(overrides)
    return DraftOrder(**base)


def test_agreement_leaves_confidence_untouched(sample_llm_extraction):
    annots = AnnotationMap()

    warnings = reconcile.apply(sample_llm_extraction, _draft(), annots)

    assert warnings == []
    assert annots["order_header.po_number"].draft_agreement == "agree"
    assert sample_llm_extraction.order_header.po_number.confidence == 0.97


def test_disagreement_demotes_the_field_and_records_both_readings(sample_llm_extraction):
    annots = AnnotationMap()

    warnings = reconcile.apply(sample_llm_extraction, _draft(po_number="PO-54321"), annots)

    annotation = annots["order_header.po_number"]
    assert annotation.draft_agreement == "disagree"
    assert annotation.draft_value == "PO-54321"
    assert sample_llm_extraction.order_header.po_number.confidence == reconcile.DISAGREEMENT_CAP
    assert any("draft/validation disagreement" in warning for warning in warnings)


def test_formatting_differences_are_not_disagreements(sample_llm_extraction):
    """"40" vs "40.0", "2026-08-01" vs "01.08.2026", "Acme Corp." vs "Acme Corp"
    are the same answer typed differently."""
    draft = _draft(customer_name="Acme Corp.")
    draft.line_items[0].quantity = "10.0"
    draft.line_items[0].requested_delivery_date = "01.08.2026"
    annots = AnnotationMap()

    warnings = reconcile.apply(sample_llm_extraction, draft, annots)

    assert warnings == []
    assert annots["line_items[0].quantity"].draft_agreement == "agree"
    assert annots["line_items[0].requested_delivery_date"].draft_agreement == "agree"


def test_unit_synonyms_are_not_disagreements(sample_llm_extraction):
    """The draft is unconstrained free text while the final pass is enum-bound,
    so "each" and EA must not read as a conflict."""
    draft = _draft()
    draft.line_items[0].unit = "each"
    annots = AnnotationMap()

    reconcile.apply(sample_llm_extraction, draft, annots)

    assert annots["line_items[0].unit"].draft_agreement == "agree"


def test_line_items_are_matched_by_sku_not_by_position(sample_llm_extraction):
    """The two models may enumerate the same order in a different order."""
    item = sample_llm_extraction.line_items[0]
    draft = _draft(
        line_items=[
            DraftLineItem(sku="SKU-OTHER", description="Something else", quantity="99"),
            DraftLineItem(
                sku="SKU-001",
                description="Widget, large",
                quantity="10",
                unit="EA",
                requested_delivery_date="2026-08-01",
                customer_ref="REF-1",
            ),
        ]
    )
    annots = AnnotationMap()

    reconcile.apply(sample_llm_extraction, draft, annots)

    assert annots["line_items[0].quantity"].draft_agreement == "agree"
    assert item.quantity.confidence == 0.95


def test_a_field_the_draft_never_saw_is_absent_not_disputed(sample_llm_extraction):
    annots = AnnotationMap()

    reconcile.apply(sample_llm_extraction, _draft(requested_ship_to=None), annots)

    assert annots["order_header.requested_ship_to"].draft_agreement == "absent"
    assert sample_llm_extraction.order_header.requested_ship_to.confidence == 0.9


def test_a_missing_draft_demotes_nothing(sample_llm_extraction):
    """Groq being down is not evidence against the validation pass."""
    annots = AnnotationMap()

    warnings = reconcile.apply(sample_llm_extraction, None, annots)

    assert warnings == []
    assert annots == {}
    assert sample_llm_extraction.order_header.po_number.confidence == 0.97
