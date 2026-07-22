"""Server-side source of truth for confidence tiers, field traversal and the
needs-review set.

The frontend mirrors these exact thresholds (see frontend/src/utils/confidence.ts)
for instant badge rendering, but the *authoritative* needs_review list is always
computed here and overwrites whatever the LLM self-reported — this guards
against the model's own needs_review list drifting from its confidence numbers.

iter_fields() is the single traversal seam for the whole backend: the grounding
check, the draft reconciliation, the date/quantity resolvers, the audit pass and
the push validator all walk the order through it rather than each re-deriving
its own list of field names. It mirrors iterateFields() in
frontend/src/utils/fieldPaths.ts, and the two must stay in step.
"""

from __future__ import annotations

from typing import Iterator, Tuple

from .schemas import LLMExtraction

RED_THRESHOLD = 0.7
GREEN_THRESHOLD = 0.85

HEADER_FIELDS = ("customer_name", "po_number", "requested_ship_to", "order_date", "currency")
LINE_ITEM_FIELDS = (
    "sku",
    "description",
    "quantity",
    "unit",
    "requested_delivery_date",
    "customer_ref",
)

# Backwards-compatible private aliases (kept so existing imports don't break).
_HEADER_FIELDS = HEADER_FIELDS
_LINE_ITEM_FIELDS = LINE_ITEM_FIELDS


def get_tier(confidence: float) -> str:
    """Returns "green" | "amber" | "red" for a raw confidence score."""
    if confidence >= GREEN_THRESHOLD:
        return "green"
    if confidence >= RED_THRESHOLD:
        return "amber"
    return "red"


def header_path(name: str) -> str:
    return f"order_header.{name}"


def line_item_path(index: int, name: str) -> str:
    return f"line_items[{index}].{name}"


def iter_fields(order: LLMExtraction) -> Iterator[Tuple[str, object]]:
    """Yields (path, field) for every scored field in the order, in display order.

    The field objects are ConfidenceField / CurrencyField / UnitField — they are
    structurally identical for these purposes (value, source_quote, assumption,
    confidence) and every caller treats them that way.
    """
    for name in HEADER_FIELDS:
        yield header_path(name), getattr(order.order_header, name)

    for index, item in enumerate(order.line_items):
        for name in LINE_ITEM_FIELDS:
            yield line_item_path(index, name), getattr(item, name)


def cap_confidence(field: object, ceiling: float) -> bool:
    """Lowers a field's confidence to `ceiling` if it is currently above it.

    Returns True when it actually changed. Every deterministic check demotes
    through here so confidence only ever moves down as a result of a failed
    check — a check can cast doubt on the model's self-assessment, never
    manufacture extra certainty on its behalf.
    """
    if field.confidence > ceiling:
        field.confidence = ceiling
        return True
    return False


def clamp_confidences(order: LLMExtraction) -> list[str]:
    """Forces every self-reported score into [0.0, 1.0]. Returns warnings.

    Structured outputs guarantees a float, not a float in range — and every
    threshold comparison downstream assumes the range holds.
    """
    warnings: list[str] = []

    for path, field in iter_fields(order):
        if not 0.0 <= field.confidence <= 1.0:
            warnings.append(
                f"{path}: reported confidence {field.confidence} is outside [0, 1]; clamped."
            )
            field.confidence = max(0.0, min(1.0, field.confidence))

    if not 0.0 <= order.overall_confidence <= 1.0:
        order.overall_confidence = max(0.0, min(1.0, order.overall_confidence))

    return warnings


def compute_needs_review(order: LLMExtraction) -> list[str]:
    """Walks every field and flags it if under-confident or based on an assumption.

    Returns dotted/bracket paths matching the frontend's fieldPaths.ts
    convention, e.g. "order_header.po_number", "line_items[0].sku".
    """
    return [
        path
        for path, field in iter_fields(order)
        if field.confidence < RED_THRESHOLD or field.assumption is not None
    ]
