"""Validation for the (possibly human-edited) payload submitted to /api/erp/push.

This is the actual approval gate, and it is deliberately paranoid about its own
inputs. Previously it read `confidence` and `edited` straight out of the request
body, which meant the gate asked the caller whether the caller had permission to
pass: posting `{"confidence": 0.0, "edited": true}` cleared it without a human
ever seeing the field.

So nothing scored is taken from the request. The submitted payload supplies
*values only*; confidence comes from the stored ExtractedOrder row, and whether
a human touched a field is derived by diffing the submitted value against the
stored one. A low-confidence field therefore clears the gate in exactly two
ways, both of which leave a record:

  edited     the value differs from what the model produced
  confirmed  the reviewer explicitly affirmed the model's value via
             `confirmed_fields`, which is recorded on the ERPPush

The second exists because "retype it to prove you looked" is a bad rule: when a
model flags its own guess at 0.4 and the guess happens to be right, the
reviewer needs a way to say so that is auditable rather than a way to fake an
edit.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from .confidence import HEADER_FIELDS, LINE_ITEM_FIELDS, RED_THRESHOLD, header_path, line_item_path
from .erp_codes import normalize_currency, normalize_unit
from .normalize import parse_quantity

_REQUIRED_HEADER_FIELDS = ("customer_name", "po_number", "requested_ship_to", "order_date", "currency")


@dataclass
class PushValidation:
    """The outcome of validating a push against its stored extraction."""

    errors: list[dict] = field(default_factory=list)
    payload: dict = field(default_factory=dict)
    edited_fields: list[str] = field(default_factory=list)
    confirmed_fields: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def _clean(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _canonicalize(path: str, value: Optional[str]) -> Optional[str]:
    """Maps a human's free-text edit back onto the ERP vocabulary."""
    if path.endswith(".unit"):
        return normalize_unit(value) or value
    if path.endswith(".currency"):
        return normalize_currency(value) or value
    return value


def _resolve_field(
    path: str, submitted: Any, stored: Any, confirmed_paths: set[str]
) -> tuple[Optional[dict], list[dict]]:
    """Builds the server's authoritative version of one field.

    Values come from the submission; confidence and evidence come from storage.
    """
    if not isinstance(stored, dict):
        return None, [
            {"field": path, "message": "This field is missing from the stored extraction."}
        ]

    stored_value = _clean(stored.get("value"))
    submitted_value = _canonicalize(path, _clean((submitted or {}).get("value")))

    edited = submitted_value != stored_value
    confirmed = path in confirmed_paths

    try:
        confidence = float(stored.get("confidence", 0.0))
    except (TypeError, ValueError):
        confidence = 0.0

    resolved = {
        "value": submitted_value,
        "source_quote": stored.get("source_quote"),
        "assumption": stored.get("assumption"),
        "confidence": confidence,
        "edited": edited,
        "confirmed": confirmed and not edited,
        "original_value": stored_value if edited else None,
    }

    errors: list[dict] = []
    if confidence < RED_THRESHOLD and not edited and not confirmed:
        errors.append(
            {
                "field": path,
                "message": (
                    f"Confidence below threshold ({confidence:.2f}). Correct this field or "
                    "explicitly confirm it before pushing."
                ),
            }
        )

    return resolved, errors


def validate_push_payload(data: dict, stored: dict) -> PushValidation:
    """Validates a submitted push against the extraction it claims to come from.

    Four checks:
    1. The submission describes the same order (same number of line items).
    2. Required header fields still have values.
    3. Every quantity parses to a positive number.
    4. Confidence gate: every field scored below RED_THRESHOLD *in storage* was
       either edited or explicitly confirmed. Amber never blocks.
    """
    result = PushValidation()

    stored_header = stored.get("order_header")
    stored_items = stored.get("line_items")
    if not isinstance(stored_header, dict) or not isinstance(stored_items, list):
        result.errors.append(
            {
                "field": "extraction_id",
                "message": "The stored extraction is unusable. Re-run the extraction and try again.",
            }
        )
        return result

    submitted_header = data.get("order_header") or {}
    submitted_items = data.get("line_items") or []
    confirmed_paths = set(data.get("confirmed_fields") or [])

    if not stored_items:
        result.errors.append({"field": "line_items", "message": "At least one line item is required."})
        return result

    if len(submitted_items) != len(stored_items):
        result.errors.append(
            {
                "field": "line_items",
                "message": (
                    f"This extraction has {len(stored_items)} line items but "
                    f"{len(submitted_items)} were submitted. Line items cannot be added or removed "
                    "during review."
                ),
            }
        )
        return result

    resolved_header: dict[str, dict] = {}
    for name in HEADER_FIELDS:
        path = header_path(name)
        resolved, errors = _resolve_field(
            path, submitted_header.get(name), stored_header.get(name), confirmed_paths
        )
        result.errors.extend(errors)
        if resolved is None:
            continue
        resolved_header[name] = resolved
        _record_review_action(result, path, resolved)

        if name in _REQUIRED_HEADER_FIELDS and not resolved["value"]:
            result.errors.append(
                {"field": path, "message": "Required header field is missing."}
            )

    resolved_items: list[dict] = []
    for index, stored_item in enumerate(stored_items):
        submitted_item = submitted_items[index] if isinstance(submitted_items[index], dict) else {}
        resolved_item: dict[str, Any] = {"line_no": index + 1}

        for name in LINE_ITEM_FIELDS:
            path = line_item_path(index, name)
            resolved, errors = _resolve_field(
                path,
                submitted_item.get(name),
                (stored_item or {}).get(name),
                confirmed_paths,
            )
            result.errors.extend(errors)
            if resolved is None:
                continue
            resolved_item[name] = resolved
            _record_review_action(result, path, resolved)

        quantity = resolved_item.get("quantity", {}).get("value")
        parsed_quantity = parse_quantity(quantity)
        if parsed_quantity is None or parsed_quantity <= 0:
            result.errors.append(
                {
                    "field": line_item_path(index, "quantity"),
                    "message": "Quantity must be a positive number.",
                }
            )

        resolved_items.append(resolved_item)

    result.payload = {"order_header": resolved_header, "line_items": resolved_items}
    return result


def _record_review_action(result: PushValidation, path: str, resolved: dict) -> None:
    if resolved["edited"]:
        result.edited_fields.append(path)
    elif resolved["confirmed"]:
        result.confirmed_fields.append(path)
