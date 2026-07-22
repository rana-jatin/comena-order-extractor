"""Canonical ERP vocabularies, and the quantity sanity check.

Structured outputs constrains what the *model* may emit for unit and currency
(see the Literal types in extraction/schemas.py), but a human editing a flagged
cell in the review UI can type anything. These normalizers are what keep the
push payload in the same vocabulary the extraction was generated in, so "boxes",
"Box" and "BOX" don't reach the ERP as three different units.

check_quantities() exists because a non-numeric quantity used to be invisible
until push time, where it surfaced as a hard 400 with no way to fix it in the
UI. Catching it during extraction turns "a couple of boxes" into a flagged
field the reviewer is asked to resolve, which is the whole premise of the app.
"""

from __future__ import annotations

from typing import Optional

from .annotations import AnnotationMap
from .confidence import cap_confidence, iter_fields
from .normalize import normalize_text, parse_quantity
from .schemas import LLMExtraction

# A quantity nobody can turn into a number is not order data yet — push it below
# the red threshold so the reviewer has to resolve it.
UNPARSEABLE_QUANTITY_CAP = 0.35

_UNIT_SYNONYMS = {
    "ea": "EA", "each": "EA", "st": "EA", "stk": "EA", "stueck": "EA", "stück": "EA",
    "pc": "PC", "pcs": "PC", "piece": "PC", "pieces": "PC",
    "cs": "CS", "case": "CS", "cases": "CS", "karton": "CS", "kartons": "CS",
    "pk": "PK", "pack": "PK", "packs": "PK", "packung": "PK", "packungen": "PK",
    "box": "BOX", "boxes": "BOX", "schachtel": "BOX",
    "pal": "PAL", "pallet": "PAL", "pallets": "PAL", "palette": "PAL", "paletten": "PAL",
    "set": "SET", "sets": "SET", "satz": "SET",
    "rol": "ROL", "roll": "ROL", "rolls": "ROL", "rolle": "ROL", "rollen": "ROL",
    "kg": "KG", "kilo": "KG", "kilogram": "KG", "kilograms": "KG", "kilogramm": "KG",
    "g": "G", "gram": "G", "grams": "G", "gramm": "G",
    "lb": "LB", "lbs": "LB", "pound": "LB", "pounds": "LB",
    "l": "L", "liter": "L", "liters": "L", "litre": "L", "litres": "L",
    "ml": "ML", "milliliter": "ML", "millilitre": "ML",
    "m": "M", "meter": "M", "meters": "M", "metre": "M", "metres": "M",
    "cm": "CM", "centimeter": "CM", "centimetre": "CM", "zentimeter": "CM",
    "ft": "FT", "foot": "FT", "feet": "FT",
    "hr": "HR", "hour": "HR", "hours": "HR", "stunde": "HR", "stunden": "HR",
}

_CURRENCY_SYNONYMS = {
    "$": "USD", "us$": "USD", "usd": "USD", "dollar": "USD", "dollars": "USD",
    "€": "EUR", "eur": "EUR", "euro": "EUR", "euros": "EUR",
    "£": "GBP", "gbp": "GBP", "pound sterling": "GBP", "sterling": "GBP",
    "chf": "CHF", "franken": "CHF", "swiss franc": "CHF",
    "sek": "SEK", "nok": "NOK", "dkk": "DKK", "pln": "PLN", "czk": "CZK",
    "cad": "CAD", "c$": "CAD", "aud": "AUD", "a$": "AUD",
    "¥": "JPY", "jpy": "JPY", "yen": "JPY", "cny": "CNY", "rmb": "CNY", "yuan": "CNY",
}


def normalize_unit(value: Optional[str]) -> Optional[str]:
    """Maps a free-text unit onto a canonical UnitCode, or None if unrecognized."""
    if not value:
        return None
    key = normalize_text(value).replace(" ", "")
    if key.upper() in {code.upper() for code in _UNIT_SYNONYMS.values()}:
        return key.upper()
    return _UNIT_SYNONYMS.get(key)


def normalize_currency(value: Optional[str]) -> Optional[str]:
    """Maps a symbol or free-text currency onto an ISO-4217 code, or None."""
    if not value:
        return None
    key = normalize_text(value)
    if len(key) == 3 and key.upper() in {code for code in _CURRENCY_SYNONYMS.values()}:
        return key.upper()
    return _CURRENCY_SYNONYMS.get(key) or _CURRENCY_SYNONYMS.get(key.replace(" ", ""))


def check_quantities(extraction: LLMExtraction, annots: AnnotationMap) -> list[str]:
    """Flags every line-item quantity that isn't a positive number. Returns warnings."""
    warnings: list[str] = []

    for path, field in iter_fields(extraction):
        if not path.endswith(".quantity"):
            continue

        parsed = parse_quantity(field.value)
        annotation = annots[path]

        if parsed is None or parsed <= 0:
            annotation.quantity_check = "unparseable"
            annotation.add_note(
                f"{field.value!r} does not read as a positive number; a reviewer has to set one."
            )
            cap_confidence(field, UNPARSEABLE_QUANTITY_CAP)
            if field.assumption is None:
                field.assumption = (
                    "Quantity could not be read as a positive number from the email — "
                    "needs a concrete value before this order can be pushed."
                )
            warnings.append(f"{path}: quantity {field.value!r} is not a positive number.")
        else:
            annotation.quantity_check = "numeric"

    return warnings
