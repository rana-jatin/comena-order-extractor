"""Value normalization shared by the deterministic post-LLM checks.

grounding.py, reconcile.py and dates.py all need to answer "are these two
strings the same value?" without tripping over formatting noise — "40" vs
"40 EA", "2026-08-01" vs "August 1, 2026", "Acme Corp." vs "acme corp". Keeping
that logic here means the three checks agree with each other by construction
instead of each growing its own slightly different comparison.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from typing import Optional

# Punctuation stripped before comparison. Deliberately does NOT include "-" or
# "/" — those are load-bearing inside SKUs (CMX-1001) and dates (2026/08/01).
_PUNCT_RE = re.compile(r"[.,;:!?()\[\]{}\"'`*_|]+")
_WS_RE = re.compile(r"\s+")

# Separators are load-bearing here, so parse_date() must NOT run its input
# through _PUNCT_RE first — stripping the dots out of "01.08.2026" leaves
# nothing any of these formats can match.
_DATE_FORMATS = (
    "%Y-%m-%d",
    "%d.%m.%Y",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%Y/%m/%d",
    "%d %B %Y",
    "%B %d %Y",
    "%d %b %Y",
    "%b %d %Y",
)


def normalize_text(value: Optional[str]) -> str:
    """Casefolded, punctuation-stripped, whitespace-collapsed form for comparison.

    NFKC-normalizes first so that composed and decomposed umlauts (a common
    difference between two models' output) compare equal.
    """
    if not value:
        return ""
    text = unicodedata.normalize("NFKC", value)
    text = _PUNCT_RE.sub(" ", text)
    text = _WS_RE.sub(" ", text)
    return text.strip().casefold()


def parse_quantity(value: Optional[str]) -> Optional[float]:
    """Best-effort numeric read of a quantity string, or None if it isn't one.

    Handles a bare number, a number with a trailing unit ("40 EA"), and both
    thousands conventions ("1,000" and "1.000"). Returns None for genuinely
    non-numeric quantities like "a couple of boxes" — which is the signal
    pipeline.py uses to flag the field for review rather than silently
    accepting it and failing at push time.
    """
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None

    match = re.search(r"\d[\d.,\s]*", text)
    if not match:
        return None
    number = _WS_RE.sub("", match.group(0)).strip(".,")
    if not number:
        return None

    # Disambiguate separators: whichever appears last is the decimal point.
    if "," in number and "." in number:
        if number.rfind(",") > number.rfind("."):
            number = number.replace(".", "").replace(",", ".")
        else:
            number = number.replace(",", "")
    elif "," in number:
        # "1,000" is thousands; "1,5" is a German decimal.
        number = number.replace(",", "" if re.fullmatch(r"\d{1,3}(,\d{3})+", number) else ".")
    elif "." in number:
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", number):
            number = number.replace(".", "")

    try:
        return float(number)
    except ValueError:
        return None


def parse_date(value: Optional[str]) -> Optional[date]:
    """Parses the date formats an LLM realistically emits, or None.

    Only commas are removed (so "August 1, 2026" reaches "%B %d %Y"); every
    other separator is left intact because the formats above depend on it.
    """
    if not value:
        return None
    text = _WS_RE.sub(" ", str(value).replace(",", " ")).strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def values_match(left: Optional[str], right: Optional[str]) -> bool:
    """True when two extracted values mean the same thing.

    Compares numerically when both parse as numbers and by calendar date when
    both parse as dates, so "40" / "40.0" and "2026-08-01" / "01.08.2026" are
    agreements rather than spurious conflicts.
    """
    if left is None or right is None:
        return left == right

    left_num, right_num = parse_quantity(left), parse_quantity(right)
    if left_num is not None and right_num is not None:
        # Only trust the numeric comparison when neither side carries extra
        # words ("40" vs "40 pallets of widgets" is not a clean number).
        if _is_mostly_numeric(left) and _is_mostly_numeric(right):
            return left_num == right_num

    left_date, right_date = parse_date(left), parse_date(right)
    if left_date is not None and right_date is not None:
        return left_date == right_date

    return normalize_text(left) == normalize_text(right)


def _is_mostly_numeric(value: str) -> bool:
    return bool(re.fullmatch(r"[\d\s.,]+[a-zA-Z]{0,4}", value.strip()))
