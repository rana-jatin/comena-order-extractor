"""Deterministic resolution of relative and ISO-week dates.

The validation prompt asks the model to turn "Liefertermin: KW 32" or "by end
of next week" into a concrete date. That is calendar arithmetic, not language
understanding — date.fromisocalendar() answers it exactly — so the model's
answer is recomputed here and overridden when it disagrees.

The phrase is read from the field's `source_quote` (the verbatim email span the
model says the value came from), falling back to its `assumption` text. That is
the second payoff of making the model quote its evidence: the quote is a
machine-readable handle on the original phrase, so the resolution can be redone
from the source rather than taken on faith.

Every resolution leaves an `assumption` on the field, which
confidence.compute_needs_review() treats as automatically review-worthy — a
date nobody actually wrote down always gets a human look, even when the
arithmetic is certain.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Optional, Tuple

from .annotations import AnnotationMap
from .confidence import iter_fields
from .normalize import parse_date
from .schemas import LLMExtraction

DATE_FIELD_NAMES = ("order_date", "requested_delivery_date")

# Rolls an ISO week that lands well before the reference date into next year:
# an order placed in December naming "KW 3" means January, not eleven months ago.
_BACKDATE_TOLERANCE = timedelta(days=60)

_ISO_WEEK_RE = re.compile(
    r"\b(?:KW|CW|Kalenderwoche|calendar\s+week|week)\s*\.?\s*(\d{1,2})\b", re.IGNORECASE
)

_WEEKDAYS = {
    "monday": 0, "mon": 0, "montag": 0,
    "tuesday": 1, "tue": 1, "tues": 1, "dienstag": 1,
    "wednesday": 2, "wed": 2, "mittwoch": 2,
    "thursday": 3, "thu": 3, "thurs": 3, "donnerstag": 3,
    "friday": 4, "fri": 4, "freitag": 4,
    "saturday": 5, "sat": 5, "samstag": 5,
    "sunday": 6, "sun": 6, "sonntag": 6,
}

_NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "ein": 1, "eine": 1, "einer": 1, "zwei": 2, "drei": 3, "vier": 4, "funf": 5, "fünf": 5, "sechs": 6,
}

_WEEKDAY_ALTERNATION = "|".join(sorted(_WEEKDAYS, key=len, reverse=True))
_COUNT_ALTERNATION = "|".join(sorted(_NUMBER_WORDS, key=len, reverse=True))

_END_NEXT_WEEK_RE = re.compile(
    r"\b(?:end\s+of\s+next\s+week|ende\s+n(?:ä|ae)chster\s+woche)\b", re.IGNORECASE
)
_END_THIS_WEEK_RE = re.compile(
    r"\b(?:end\s+of\s+(?:this\s+|the\s+)?week|ende\s+dieser\s+woche)\b", re.IGNORECASE
)
_NEXT_WEEKDAY_RE = re.compile(
    rf"\b(?:next|n(?:ä|ae)chsten?|kommenden?)\s+({_WEEKDAY_ALTERNATION})\b", re.IGNORECASE
)
_IN_N_UNITS_RE = re.compile(
    rf"\b(?:in|within|innerhalb\s+von)\s+(\d+|{_COUNT_ALTERNATION})\s+"
    r"(days?|weeks?|tagen?|wochen?)\b",
    re.IGNORECASE,
)
_NEXT_WEEK_RE = re.compile(r"\b(?:next\s+week|n(?:ä|ae)chste\s+woche)\b", re.IGNORECASE)
_TOMORROW_RE = re.compile(r"\b(?:tomorrow|morgen)\b", re.IGNORECASE)


def resolve_iso_week(week: int, reference_date: date) -> Optional[date]:
    """Monday of ISO week `week`, in whichever year makes sense from the reference."""
    if not 1 <= week <= 53:
        return None
    for year in (reference_date.year, reference_date.year + 1):
        try:
            candidate = date.fromisocalendar(year, week, 1)
        except ValueError:  # week 53 in a 52-week year
            continue
        if candidate >= reference_date - _BACKDATE_TOLERANCE:
            return candidate
    return None


def _monday_of_week(reference_date: date, weeks_ahead: int = 0) -> date:
    return reference_date - timedelta(days=reference_date.weekday()) + timedelta(weeks=weeks_ahead)


def resolve_phrase(text: str, reference_date: date) -> Optional[Tuple[date, str]]:
    """Resolves a relative/ISO-week date phrase to (date, human explanation).

    Returns None when the text contains no phrase this module is confident
    about — an explicit date like "2026-08-01" is left entirely alone.
    """
    if not text:
        return None

    match = _ISO_WEEK_RE.search(text)
    if match:
        week = int(match.group(1))
        resolved = resolve_iso_week(week, reference_date)
        if resolved is not None:
            return resolved, (
                f"Resolved from '{match.group(0).strip()}' (ISO week {week}) to the Monday "
                f"of that week, {resolved.isoformat()}."
            )

    if _END_NEXT_WEEK_RE.search(text):
        resolved = _monday_of_week(reference_date, weeks_ahead=1) + timedelta(days=4)
        return resolved, (
            f"Resolved 'end of next week' to Friday of the following ISO week "
            f"({resolved.isoformat()}), relative to the {reference_date.isoformat()} reference date."
        )

    if _END_THIS_WEEK_RE.search(text):
        resolved = _monday_of_week(reference_date) + timedelta(days=4)
        return resolved, (
            f"Resolved 'end of this week' to Friday of the current ISO week "
            f"({resolved.isoformat()}), relative to the {reference_date.isoformat()} reference date."
        )

    match = _NEXT_WEEKDAY_RE.search(text)
    if match:
        weekday = _WEEKDAYS[match.group(1).lower()]
        resolved = _monday_of_week(reference_date, weeks_ahead=1) + timedelta(days=weekday)
        return resolved, (
            f"Resolved '{match.group(0).strip()}' to {resolved.isoformat()} — the named weekday "
            f"in the ISO week after the {reference_date.isoformat()} reference date."
        )

    match = _IN_N_UNITS_RE.search(text)
    if match:
        raw_count = match.group(1).lower()
        count = int(raw_count) if raw_count.isdigit() else _NUMBER_WORDS[raw_count]
        unit = match.group(2).lower()
        delta = timedelta(weeks=count) if unit.startswith(("week", "wochen", "woche")) else timedelta(days=count)
        resolved = reference_date + delta
        return resolved, (
            f"Resolved '{match.group(0).strip()}' to {resolved.isoformat()}, relative to the "
            f"{reference_date.isoformat()} reference date."
        )

    if _NEXT_WEEK_RE.search(text):
        resolved = _monday_of_week(reference_date, weeks_ahead=1)
        return resolved, (
            f"Resolved 'next week' to the Monday of the following ISO week "
            f"({resolved.isoformat()}), relative to the {reference_date.isoformat()} reference date."
        )

    if _TOMORROW_RE.search(text):
        resolved = reference_date + timedelta(days=1)
        return resolved, f"Resolved 'tomorrow' to {resolved.isoformat()}."

    return None


def apply(extraction: LLMExtraction, reference_date: date, annots: AnnotationMap) -> None:
    """Recomputes every date field whose evidence contains a resolvable phrase.

    Mutates the extraction in place: a date the model got wrong is replaced with
    the computed one, and the assumption is rewritten to say what happened.
    """
    for path, field in iter_fields(extraction):
        if path.rsplit(".", 1)[-1] not in DATE_FIELD_NAMES:
            continue

        evidence = field.source_quote or field.assumption or ""
        resolution = resolve_phrase(evidence, reference_date)
        if resolution is None:
            continue

        resolved, explanation = resolution
        annotation = annots[path]

        if parse_date(field.value) == resolved:
            annotation.date_check = "verified"
            annotation.add_note("Recomputed independently from the quoted phrase; the model agreed.")
            field.assumption = explanation
        else:
            annotation.date_check = "corrected"
            annotation.add_note(
                f"Model returned {field.value!r}; recomputed from the quoted phrase to "
                f"{resolved.isoformat()}."
            )
            field.value = resolved.isoformat()
            field.assumption = (
                f"{explanation} The model originally returned a different date, which was "
                "overridden by the server's calendar calculation."
            )
