"""Assembles the API payload from a pipeline run.

Kept separate from views.py because this is where two things get merged that
are deliberately kept apart everywhere else: what the model produced
(extraction/schemas.py) and what the server concluded about it
(extraction/annotations.py). The review UI wants those on the same object —
a cell needs the value, the quote, and whether the quote checked out — while
the LLM schema must never contain fields the model could author.
"""

from __future__ import annotations

from typing import Any

from .annotations import AnnotationMap, FieldAnnotation
from .confidence import (
    HEADER_FIELDS,
    LINE_ITEM_FIELDS,
    compute_needs_review,
    header_path,
    line_item_path,
)
from .pipeline import ExtractionResult

_EMPTY_ANNOTATION = FieldAnnotation().as_dict()


def _field_dict(path: str, field: Any, annots: AnnotationMap) -> dict:
    payload = field.model_dump()
    annotation = annots.get(path)
    payload["annotation"] = annotation.as_dict() if annotation else dict(_EMPTY_ANNOTATION)
    return payload


def build_extraction_payload(result: ExtractionResult) -> dict:
    """The structured order exactly as the frontend receives and re-submits it."""
    extraction = result.extraction
    annots = result.annotations

    order_header = {
        name: _field_dict(header_path(name), getattr(extraction.order_header, name), annots)
        for name in HEADER_FIELDS
    }

    line_items = []
    for index, item in enumerate(extraction.line_items):
        entry: dict[str, Any] = {"line_no": item.line_no}
        for name in LINE_ITEM_FIELDS:
            entry[name] = _field_dict(line_item_path(index, name), getattr(item, name), annots)
        line_items.append(entry)

    return {
        "order_header": order_header,
        "line_items": line_items,
        "overall_confidence": extraction.overall_confidence,
        "needs_review": compute_needs_review(extraction),
        "warnings": result.warnings,
        "stage_metrics": [metric.as_dict() for metric in result.stage_metrics],
        "reference_date": result.reference_date.isoformat(),
        "draft_available": result.draft_available,
    }


# The subset persisted on ExtractedOrder.extracted_json. Telemetry and warnings
# live in their own columns, and this is what validators.py diffs a push
# against, so it holds exactly the order data and nothing else.
STORED_KEYS = ("order_header", "line_items", "overall_confidence", "needs_review")


def storage_subset(payload: dict) -> dict:
    return {key: payload[key] for key in STORED_KEYS}
