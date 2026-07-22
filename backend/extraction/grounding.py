"""Verifies that each extracted value's quoted evidence really exists in the email.

This is the check that makes "confidence-gated automation" mean something. A
self-reported confidence score is the model's opinion of its own work, and a
confidently hallucinated SKU arrives at 0.95 looking exactly like a correct
one. Requiring a verbatim `source_quote` per field and then testing that quote
against the source email is a falsifiable check the model cannot author: if the
span it cited isn't in the email, the value did not come from the email.

Deliberately tolerant matching — whitespace, case, and light punctuation
differences are formatting noise from a model re-typing a span, not evidence of
fabrication. What it catches is a quote whose *words* are not there at all.
"""

from __future__ import annotations

from .annotations import (
    GROUNDED_MISSING_QUOTE,
    GROUNDED_NO_VALUE,
    GROUNDED_NOT_FOUND,
    GROUNDED_VERIFIED,
    AnnotationMap,
)
from .confidence import cap_confidence, iter_fields
from .normalize import normalize_text
from .schemas import LLMExtraction

# A value whose quote is nowhere in the email is the hallucination case: force
# it red so it cannot reach the ERP without a human retyping it.
UNGROUNDED_CAP = 0.3

# A value asserted with no quote at all is not necessarily wrong, but it is
# unverifiable — amber-to-red, so it surfaces in the review list.
MISSING_QUOTE_CAP = 0.6


def apply(extraction: LLMExtraction, email_text: str, annots: AnnotationMap) -> list[str]:
    """Grounds every field against the source email. Mutates in place; returns warnings."""
    haystack = normalize_text(email_text)
    warnings: list[str] = []

    for path, field in iter_fields(extraction):
        annotation = annots[path]

        if field.value is None or str(field.value).strip() == "":
            # Nothing was claimed, so there is nothing to fabricate. A missing
            # value is handled by the confidence score the model gave it.
            annotation.grounded = GROUNDED_NO_VALUE
            continue

        quote = (field.source_quote or "").strip()
        if not quote:
            annotation.grounded = GROUNDED_MISSING_QUOTE
            annotation.add_note("No source quote was provided, so this value could not be verified.")
            cap_confidence(field, MISSING_QUOTE_CAP)
            continue

        if normalize_text(quote) in haystack:
            annotation.grounded = GROUNDED_VERIFIED
            continue

        annotation.grounded = GROUNDED_NOT_FOUND
        annotation.add_note(
            f"The quoted evidence {quote!r} does not appear in the email — the value may be "
            "fabricated."
        )
        cap_confidence(field, UNGROUNDED_CAP)
        warnings.append(f"{path}: source quote not found in the email.")

    return warnings
