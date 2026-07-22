"""Grounding is what makes a self-reported confidence score falsifiable."""

from extraction import grounding
from extraction.annotations import AnnotationMap

EMAIL = """Subject: Purchase Order #PO-48213 - Northwind Retail Group

PO Number: PO-48213
Ship To: 4400 Distribution Way, Columbus, OH 43215
1. SKU: CMX-1001 - Industrial Shelving Unit - Qty: 40
"""


def test_a_quote_present_in_the_email_is_verified(sample_llm_extraction):
    field = sample_llm_extraction.order_header.po_number
    field.value = "PO-48213"
    field.source_quote = "PO Number: PO-48213"
    annots = AnnotationMap()

    grounding.apply(sample_llm_extraction, EMAIL, annots)

    assert annots["order_header.po_number"].grounded == "verified"
    assert field.confidence == 0.97  # untouched


def test_a_fabricated_value_is_forced_red(sample_llm_extraction):
    field = sample_llm_extraction.order_header.po_number
    field.value = "PO-99999"
    field.source_quote = "PO Number: PO-99999"
    field.confidence = 0.96  # confidently wrong, which is the whole problem
    annots = AnnotationMap()

    warnings = grounding.apply(sample_llm_extraction, EMAIL, annots)

    assert annots["order_header.po_number"].grounded == "not_found"
    assert field.confidence <= grounding.UNGROUNDED_CAP
    assert any("order_header.po_number" in warning for warning in warnings)


def test_a_value_asserted_without_evidence_is_demoted_but_not_condemned(sample_llm_extraction):
    field = sample_llm_extraction.order_header.customer_name
    field.value = "Northwind Retail Group"
    field.source_quote = None
    field.confidence = 0.95
    annots = AnnotationMap()

    grounding.apply(sample_llm_extraction, EMAIL, annots)

    assert annots["order_header.customer_name"].grounded == "missing_quote"
    assert field.confidence == grounding.MISSING_QUOTE_CAP


def test_matching_tolerates_whitespace_case_and_punctuation_noise(sample_llm_extraction):
    field = sample_llm_extraction.line_items[0].sku
    field.value = "CMX-1001"
    field.source_quote = "sku:   cmx-1001"
    annots = AnnotationMap()

    grounding.apply(sample_llm_extraction, EMAIL, annots)

    assert annots["line_items[0].sku"].grounded == "verified"


def test_a_null_value_has_nothing_to_ground(sample_llm_extraction):
    field = sample_llm_extraction.line_items[0].customer_ref
    field.value = None
    field.source_quote = None
    field.confidence = 0.25
    annots = AnnotationMap()

    grounding.apply(sample_llm_extraction, EMAIL, annots)

    assert annots["line_items[0].customer_ref"].grounded == "no_value"
    assert field.confidence == 0.25  # not demoted further for being honestly empty


def test_grounding_never_raises_confidence(sample_llm_extraction):
    field = sample_llm_extraction.order_header.po_number
    field.value = "PO-48213"
    field.source_quote = "PO Number: PO-48213"
    field.confidence = 0.42

    grounding.apply(sample_llm_extraction, EMAIL, AnnotationMap())

    assert field.confidence == 0.42
