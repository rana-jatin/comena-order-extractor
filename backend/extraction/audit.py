"""Final consistency pass over the assembled extraction.

Everything before this checks individual fields. This checks the order as a
whole: that line numbering is actually sequential, that the same SKU wasn't
emitted twice, that an order has items at all — and it takes ownership of
`overall_confidence`, which was previously the one number the server accepted
from the model on faith while recomputing `needs_review` two lines away.

The recomputation is deliberately pessimistic (see OVERALL_MIN_WEIGHT): an
order is only as pushable as its weakest field, so a single fabricated SKU
should visibly drag the headline number down rather than being averaged away by
a dozen confident ones.
"""

from __future__ import annotations

from .annotations import AnnotationMap
from .confidence import iter_fields, line_item_path
from .normalize import normalize_text
from .schemas import LLMExtraction

# overall = MEAN_WEIGHT * mean(field confidences) + MIN_WEIGHT * min(field confidences)
OVERALL_MEAN_WEIGHT = 0.6
OVERALL_MIN_WEIGHT = 0.4


def apply(extraction: LLMExtraction, annots: AnnotationMap) -> list[str]:
    """Runs every whole-order check. Mutates in place; returns human-readable warnings."""
    warnings: list[str] = []

    warnings.extend(_renumber_line_items(extraction))
    warnings.extend(_flag_duplicate_skus(extraction, annots))
    warnings.extend(_check_completeness(extraction))
    _recompute_overall_confidence(extraction)

    return warnings


def _renumber_line_items(extraction: LLMExtraction) -> list[str]:
    warnings: list[str] = []
    for index, item in enumerate(extraction.line_items, start=1):
        if item.line_no != index:
            warnings.append(
                f"line_items[{index - 1}]: line_no was {item.line_no}, renumbered to {index}."
            )
            item.line_no = index
    return warnings


def _flag_duplicate_skus(extraction: LLMExtraction, annots: AnnotationMap) -> list[str]:
    warnings: list[str] = []
    seen: dict[str, int] = {}

    for index, item in enumerate(extraction.line_items):
        sku = normalize_text(item.sku.value)
        if not sku:
            continue
        if sku in seen:
            path = line_item_path(index, "sku")
            first_line = seen[sku] + 1
            annots[path].add_note(
                f"The same SKU also appears on line {first_line} — these may be one order line "
                "that was split, or a genuine repeat."
            )
            warnings.append(
                f"{path}: SKU {item.sku.value!r} duplicates line {first_line}."
            )
        else:
            seen[sku] = index

    return warnings


def _check_completeness(extraction: LLMExtraction) -> list[str]:
    warnings: list[str] = []

    if not extraction.line_items:
        warnings.append("No line items were extracted — an order needs at least one.")

    if not extraction.order_header.currency.value:
        warnings.append(
            "No currency could be determined from the email; a reviewer has to supply one."
        )

    return warnings


def _recompute_overall_confidence(extraction: LLMExtraction) -> None:
    scores = [field.confidence for _, field in iter_fields(extraction)]
    if not scores:
        extraction.overall_confidence = 0.0
        return

    mean_score = sum(scores) / len(scores)
    extraction.overall_confidence = round(
        OVERALL_MEAN_WEIGHT * mean_score + OVERALL_MIN_WEIGHT * min(scores), 3
    )
