"""Turns the Groq draft from a discarded scaffold into an actual signal.

The point of running a fast model and then a strong one is not just that the
strong one corrects the fast one — it is that *where they disagree* is
information about how hard the email was. Previously the draft was interpolated
into the validation prompt and then dropped, so the second provider cost
latency and money and produced nothing measurable. Here, two independent reads
of the same email are diffed, and a field the two models read differently is
demoted so a human looks at it.

Comparison is deliberately generous (see extraction/normalize.py): formatting
differences, unit synonyms and equivalent date spellings are agreements. Line
items are aligned by SKU or description before being compared, because the two
models may enumerate the same order in a different order and index-wise
comparison would invent conflicts that aren't there.
"""

from __future__ import annotations

import re
from typing import Optional

from .annotations import DRAFT_ABSENT, DRAFT_AGREE, DRAFT_DISAGREE, AnnotationMap
from .confidence import cap_confidence, iter_fields
from .erp_codes import normalize_currency, normalize_unit
from .normalize import normalize_text, values_match
from .schemas import DraftLineItem, DraftOrder, LLMExtraction

# Two models reading the same span differently is a genuine ambiguity signal —
# drop below the red threshold so it lands in the review list rather than
# quietly going out at the strong model's self-assessed confidence.
DISAGREEMENT_CAP = 0.6

_HEADER_PATH_RE = re.compile(r"^order_header\.(\w+)$")
_LINE_ITEM_PATH_RE = re.compile(r"^line_items\[(\d+)\]\.(\w+)$")


def _align_line_items(extraction: LLMExtraction, draft: DraftOrder) -> dict[int, DraftLineItem]:
    """Maps final line-item index -> the draft item describing the same product.

    Matches on SKU first, then description, and only then falls back to
    position, so a draft that listed the same items in a different order still
    compares like-for-like.
    """
    remaining = list(enumerate(draft.line_items))
    aligned: dict[int, DraftLineItem] = {}

    for key in ("sku", "description"):
        for index, item in enumerate(extraction.line_items):
            if index in aligned:
                continue
            target = normalize_text(getattr(item, key).value)
            if not target:
                continue
            for position, draft_item in remaining:
                if normalize_text(getattr(draft_item, key)) == target:
                    aligned[index] = draft_item
                    remaining = [entry for entry in remaining if entry[0] != position]
                    break

    for index in range(len(extraction.line_items)):
        if index in aligned:
            continue
        match = next((entry for entry in remaining if entry[0] == index), None)
        if match is not None:
            aligned[index] = match[1]
            remaining = [entry for entry in remaining if entry[0] != index]

    return aligned


def _draft_value(
    path: str, draft: DraftOrder, aligned: dict[int, DraftLineItem]
) -> Optional[str]:
    header_match = _HEADER_PATH_RE.match(path)
    if header_match:
        return getattr(draft, header_match.group(1), None)

    line_match = _LINE_ITEM_PATH_RE.match(path)
    if line_match:
        draft_item = aligned.get(int(line_match.group(1)))
        if draft_item is not None:
            return getattr(draft_item, line_match.group(2), None)

    return None


def _comparable(path: str, value: Optional[str]) -> Optional[str]:
    """Puts a draft value in the same vocabulary as the (enum-constrained) final one."""
    if path.endswith(".unit"):
        return normalize_unit(value) or value
    if path.endswith(".currency"):
        return normalize_currency(value) or value
    return value


def apply(extraction: LLMExtraction, draft: Optional[DraftOrder], annots: AnnotationMap) -> list[str]:
    """Diffs the draft against the final extraction. Mutates in place; returns warnings."""
    if draft is None:
        # Groq was unavailable. Absence of a second opinion is not evidence
        # against the first one, so nothing is demoted.
        return []

    aligned = _align_line_items(extraction, draft)
    warnings: list[str] = []

    for path, field in iter_fields(extraction):
        annotation = annots[path]
        raw_draft_value = _draft_value(path, draft, aligned)

        if not raw_draft_value or field.value is None or str(field.value).strip() == "":
            annotation.draft_agreement = DRAFT_ABSENT
            continue

        draft_value = _comparable(path, str(raw_draft_value))

        if values_match(draft_value, field.value):
            annotation.draft_agreement = DRAFT_AGREE
            continue

        annotation.draft_agreement = DRAFT_DISAGREE
        annotation.draft_value = str(raw_draft_value)
        annotation.add_note(
            f"The draft model read this as {raw_draft_value!r}; the validation model returned "
            f"{field.value!r}. Two independent reads disagree."
        )
        cap_confidence(field, DISAGREEMENT_CAP)
        warnings.append(f"{path}: draft/validation disagreement ({raw_draft_value!r} vs {field.value!r}).")

    return warnings
