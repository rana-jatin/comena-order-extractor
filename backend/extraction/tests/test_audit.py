"""Whole-order consistency, and server ownership of overall_confidence."""

import copy

from extraction import audit
from extraction.annotations import AnnotationMap
from extraction.confidence import clamp_confidences, iter_fields


def test_line_items_are_renumbered_sequentially(sample_llm_extraction):
    second = copy.deepcopy(sample_llm_extraction.line_items[0])
    second.line_no = 7
    sample_llm_extraction.line_items.append(second)

    warnings = audit.apply(sample_llm_extraction, AnnotationMap())

    assert [item.line_no for item in sample_llm_extraction.line_items] == [1, 2]
    assert any("renumbered" in warning for warning in warnings)


def test_duplicate_skus_are_flagged_on_the_second_occurrence(sample_llm_extraction):
    duplicate = copy.deepcopy(sample_llm_extraction.line_items[0])
    sample_llm_extraction.line_items.append(duplicate)
    annots = AnnotationMap()

    warnings = audit.apply(sample_llm_extraction, annots)

    assert any("duplicates line 1" in warning for warning in warnings)
    assert annots["line_items[1].sku"].notes


def test_a_missing_currency_is_reported(sample_llm_extraction):
    sample_llm_extraction.order_header.currency.value = None

    warnings = audit.apply(sample_llm_extraction, AnnotationMap())

    assert any("currency" in warning for warning in warnings)


def test_an_order_with_no_line_items_is_reported(sample_llm_extraction):
    sample_llm_extraction.line_items = []

    warnings = audit.apply(sample_llm_extraction, AnnotationMap())

    assert any("No line items" in warning for warning in warnings)


def test_overall_confidence_is_recomputed_not_taken_from_the_model(sample_llm_extraction):
    sample_llm_extraction.overall_confidence = 0.99

    audit.apply(sample_llm_extraction, AnnotationMap())

    scores = [field.confidence for _, field in iter_fields(sample_llm_extraction)]
    expected = audit.OVERALL_MEAN_WEIGHT * (sum(scores) / len(scores)) + (
        audit.OVERALL_MIN_WEIGHT * min(scores)
    )
    assert sample_llm_extraction.overall_confidence == round(expected, 3)


def test_one_bad_field_visibly_drags_the_headline_number_down(sample_llm_extraction):
    audit.apply(sample_llm_extraction, AnnotationMap())
    clean = sample_llm_extraction.overall_confidence

    sample_llm_extraction.line_items[0].sku.confidence = 0.1
    audit.apply(sample_llm_extraction, AnnotationMap())

    assert sample_llm_extraction.overall_confidence < clean - 0.05


def test_out_of_range_scores_are_clamped_before_any_threshold_is_applied(sample_llm_extraction):
    sample_llm_extraction.order_header.po_number.confidence = 1.4
    sample_llm_extraction.line_items[0].sku.confidence = -0.2

    warnings = clamp_confidences(sample_llm_extraction)

    assert sample_llm_extraction.order_header.po_number.confidence == 1.0
    assert sample_llm_extraction.line_items[0].sku.confidence == 0.0
    assert len(warnings) == 2
