"""Pydantic models defining the extraction contract.

LLMExtraction is the authoritative shape produced by the OpenAI validation
pass (extraction/openai_client.py) via structured outputs — every field is
guaranteed present, every value carries a self-reported confidence, and every
value carries the verbatim email span it came from.

Two things about the field order below are deliberate, because structured
outputs generate properties in declaration order:

  * `value` -> `source_quote` -> `assumption` -> `confidence`. The model
    commits to a value, then to the evidence for it, and only then scores its
    own confidence — so the score is conditioned on the evidence it just had
    to produce, rather than being asserted up front.
  * `source_quote` is what makes confidence checkable. extraction/grounding.py
    verifies the quote really occurs in the source email and demotes the field
    when it does not, which turns a self-reported number into one the server
    can falsify. See also the provenance highlighting in the review UI.

Server-computed annotations (grounding result, draft/final disagreement,
whether a human edited the field) are deliberately NOT on these models: strict
structured outputs marks every property required, so anything declared here is
something the model is asked to invent. Those live in extraction/annotations.py
and are merged in when the API payload is built.

DraftOrder is a deliberately looser, confidence-free shape used only for
Groq's best-effort first pass (extraction/groq_client.py). It exists to give
the draft a validated shape before it is embedded in the validation prompt,
and to give extraction/reconcile.py something typed to diff the final
extraction against; it is never returned to the frontend on its own.
"""

from __future__ import annotations

from typing import Any, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, field_validator

# Constrained vocabularies. An ERP consumes codes, not prose — leaving these as
# free text let the model emit "boxes" / "Box" / "BOX" / "CS" interchangeably
# for the same concept. Structured outputs enforces membership at generation
# time; extraction/erp_codes.py normalizes human edits to the same sets.
CurrencyCode = Literal[
    "USD", "EUR", "GBP", "CHF", "SEK", "NOK", "DKK", "PLN", "CZK", "CAD", "AUD", "JPY", "CNY"
]

UnitCode = Literal[
    "EA",  # each
    "PC",  # piece
    "CS",  # case
    "PK",  # pack
    "BOX",
    "PAL",  # pallet
    "SET",
    "ROL",  # roll
    "KG",
    "G",
    "LB",
    "L",
    "ML",
    "M",
    "CM",
    "FT",
    "HR",
]


class ConfidenceField(BaseModel):
    value: Optional[str] = None
    # The verbatim span of the source email this value came from. Never a
    # paraphrase — extraction/grounding.py checks it against the email text.
    source_quote: Optional[str] = None
    # Populated only when a relative date ("next Tuesday") or an ISO week
    # ("KW 32") had to be resolved to a concrete date, or when some other
    # inference was required — lets the reviewer see *why* a value was
    # inferred rather than stated outright.
    assumption: Optional[str] = None
    confidence: float


class CurrencyField(BaseModel):
    value: Optional[CurrencyCode] = None
    source_quote: Optional[str] = None
    assumption: Optional[str] = None
    confidence: float


class UnitField(BaseModel):
    value: Optional[UnitCode] = None
    source_quote: Optional[str] = None
    assumption: Optional[str] = None
    confidence: float


class OrderHeader(BaseModel):
    customer_name: ConfidenceField
    po_number: ConfidenceField
    requested_ship_to: ConfidenceField
    order_date: ConfidenceField
    currency: CurrencyField


class LineItem(BaseModel):
    line_no: int
    sku: ConfidenceField  # value is null when no SKU/product code appears in the source email
    description: ConfidenceField
    quantity: ConfidenceField
    unit: UnitField
    requested_delivery_date: ConfidenceField
    customer_ref: ConfidenceField


class LLMExtraction(BaseModel):
    order_header: OrderHeader
    line_items: List[LineItem]
    overall_confidence: float


def _as_optional_str(value: Any) -> Optional[str]:
    """Coerces whatever a fast model emitted into a string, or drops it.

    The draft pass is prompted for JSON but not schema-constrained, so numbers
    arrive unquoted (`"quantity": 40`) and the occasional field arrives as a
    nested object. Numbers become strings; anything structurally unexpected is
    discarded rather than allowed to fail the whole draft — a partially usable
    draft is still a usable second opinion.
    """
    if value is None or isinstance(value, str):
        return value
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return str(value)
    return None


class DraftLineItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    sku: Optional[str] = None
    description: Optional[str] = None
    quantity: Optional[str] = None
    unit: Optional[str] = None
    requested_delivery_date: Optional[str] = None
    customer_ref: Optional[str] = None

    @field_validator(
        "sku", "description", "quantity", "unit", "requested_delivery_date", "customer_ref",
        mode="before",
    )
    @classmethod
    def _coerce_scalar(cls, value: Any) -> Optional[str]:
        return _as_optional_str(value)


class DraftOrder(BaseModel):
    model_config = ConfigDict(extra="ignore")

    customer_name: Optional[str] = None
    po_number: Optional[str] = None
    requested_ship_to: Optional[str] = None
    order_date: Optional[str] = None
    currency: Optional[str] = None
    line_items: List[DraftLineItem] = []

    @field_validator(
        "customer_name", "po_number", "requested_ship_to", "order_date", "currency", mode="before"
    )
    @classmethod
    def _coerce_scalar(cls, value: Any) -> Optional[str]:
        return _as_optional_str(value)

    @field_validator("line_items", mode="before")
    @classmethod
    def _drop_unusable_items(cls, value: Any) -> list:
        """Keeps the items that can become line items, discards the rest.

        Accepts already-constructed DraftLineItems as well as raw dicts: this
        runs on direct construction (tests, reconcile fixtures) just as much as
        on parsed provider JSON, and dropping typed items there would silently
        empty the draft.
        """
        if not isinstance(value, list):
            return []
        return [item for item in value if isinstance(item, (dict, DraftLineItem))]
