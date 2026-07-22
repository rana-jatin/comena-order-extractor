"""Server-computed, per-field annotations produced by the deterministic checks.

These are the things the *server* concluded about a field after the LLM was
done with it: whether the model's quoted evidence actually appears in the
email, whether the two providers agreed, whether a date the model claimed to
resolve survives being recomputed. They are kept out of extraction/schemas.py
on purpose — strict structured outputs marks every declared property required,
so anything on the Pydantic models is something the model gets asked to
fabricate. A check the model can author is not a check.

Keyed by the same dotted/bracket field paths as compute_needs_review():
"order_header.po_number", "line_items[0].sku".
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

# Grounding outcomes (extraction/grounding.py)
GROUNDED_VERIFIED = "verified"  # quote found verbatim in the email
GROUNDED_NOT_FOUND = "not_found"  # quote given but absent from the email
GROUNDED_MISSING_QUOTE = "missing_quote"  # value asserted with no evidence at all
GROUNDED_NO_VALUE = "no_value"  # nothing claimed, nothing to ground

# Draft/final agreement outcomes (extraction/reconcile.py)
DRAFT_AGREE = "agree"
DRAFT_DISAGREE = "disagree"
DRAFT_ABSENT = "absent"  # the draft had nothing to say about this field


@dataclass
class FieldAnnotation:
    grounded: Optional[str] = None
    draft_agreement: Optional[str] = None
    draft_value: Optional[str] = None
    date_check: Optional[str] = None  # "verified" | "corrected"
    quantity_check: Optional[str] = None  # "numeric" | "unparseable"
    notes: list[str] = field(default_factory=list)

    def add_note(self, note: str) -> None:
        if note not in self.notes:
            self.notes.append(note)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class AnnotationMap(defaultdict):
    """defaultdict[str, FieldAnnotation] — every path has an annotation on demand."""

    def __init__(self) -> None:
        super().__init__(FieldAnnotation)

    def as_dict(self) -> dict[str, dict[str, Any]]:
        return {path: annotation.as_dict() for path, annotation in self.items()}
