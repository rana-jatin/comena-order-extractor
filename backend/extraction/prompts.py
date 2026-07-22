"""Extraction prompts, kept in their own module so they're easy to review in
isolation from the request/response plumbing.

Two prompts, matching the two-stage pipeline in extraction/pipeline.py:

  build_draft_prompt(email_text)
      For Groq (extraction/groq_client.py). Lightweight — asks for a rough,
      confidence-free JSON draft. This is a best-effort scaffold only; a bad
      or missing draft never blocks the pipeline (see groq_client.draft_extract).
      Its second job is to be an *independent* read of the email, which
      extraction/reconcile.py diffs against the final extraction — which is why
      it must not be told what the careful pass concluded.

  build_validation_prompt(email_text, draft, reference_date)
      For OpenAI (extraction/openai_client.py). This is the authoritative
      pass: it owns confidence scoring, evidence quoting, bilingual (EN/DE)
      date resolution and null-SKU handling, and its output is enforced against
      the LLMExtraction schema via OpenAI structured outputs.

The validation prompt leans on three things the server checks afterwards, and
says so explicitly, because a model told its work will be verified behaves
differently from one that isn't: source quotes are matched against the email
(extraction/grounding.py), resolved dates are recomputed
(extraction/dates.py), and quantities must parse as numbers
(extraction/erp_codes.py).
"""

from __future__ import annotations

import json
from datetime import date

# ---------------------------------------------------------------------------
# Draft prompt (Groq) — fast, rough, no confidence scoring.
# ---------------------------------------------------------------------------

_DRAFT_SYSTEM_PROMPT = """\
You are a fast first-pass order-entry assistant. Given a raw customer order \
email (which may be in English or German), quickly pull out the order header \
and line items as JSON. Speed and rough coverage matter more than precision \
here — a second, more careful pass will check and correct your work.

Respond with a single JSON object shaped exactly like this example \
(omit or use null for anything not present in the email; do not guess or \
invent values):

{
  "customer_name": "Acme Corp",
  "po_number": "PO-12345",
  "requested_ship_to": "123 Main St, Springfield",
  "order_date": "2026-07-01",
  "currency": "USD",
  "line_items": [
    {
      "sku": "SKU-001",
      "description": "Widget, large",
      "quantity": "10",
      "unit": "EA",
      "requested_delivery_date": "2026-07-15",
      "customer_ref": "REF-1"
    }
  ]
}

Notes:
- German emails often say "Bestellung" (order), "Liefertermin" (delivery \
date), "Menge" (quantity), "Artikel-Nr." (SKU/article number).
- If no SKU or product code is present for an item, leave "sku" as null — \
never invent one.
- Copy dates exactly as the email writes them. Do NOT resolve relative dates \
or calendar weeks; leave "KW 32" or "next Tuesday" as-is.
- Ignore greetings, pleasantries, and signature blocks (name/title/phone) — \
they are not order data.
- Return ONLY the JSON object, no other text.
"""


def build_draft_prompt(email_text: str) -> tuple[str, str]:
    user_prompt = f"Email:\n---\n{email_text}\n---"
    return _DRAFT_SYSTEM_PROMPT, user_prompt


# ---------------------------------------------------------------------------
# Validation prompt (OpenAI) — authoritative, schema-enforced, confidence-scored.
# ---------------------------------------------------------------------------

_VALIDATION_SYSTEM_PROMPT = """\
You are an expert order-entry assistant for Comena, converting raw customer \
order emails into ERP-ready structured data. Emails may be in English or \
German. You will be given the original email and a rough draft extraction \
from a faster first-pass model — the draft is a hint, not ground truth. The \
email text is always the source of truth; correct or discard anything in the \
draft that the email doesn't actually support.

## Work in this order, per field
1. Find the value in the email.
2. Copy the exact span you found it in into "source_quote" — verbatim, \
character for character, as it appears in the email. Never paraphrase, \
reformat, translate, or summarize a quote.
3. Note any assumption you had to make in "assumption".
4. Only then score your "confidence" in the value, given the evidence you just \
quoted.

Every source_quote is checked against the email by the server. A quote that \
cannot be found is treated as a fabricated value and the field is forced to \
the lowest confidence tier, so quoting accurately is strictly better for you \
than quoting loosely. If a value is genuinely not in the email, set the value \
to null rather than inventing evidence for it.

## Bilingual glossary (German -> English)
- "Bestellung" / "Bestellnummer" -> order / PO number
- "Liefertermin" -> requested delivery date
- "Menge" -> quantity, "Stück"/"Einheit" -> unit, "Artikel-Nr." -> SKU
- "Kundenreferenz" -> customer reference
- Preserve German names, addresses, and text (including umlauts a-diaeresis, \
o-diaeresis, u-diaeresis and sharp-s) exactly as written — do not \
transliterate or strip diacritics.

## Date resolution
Today's reference date is given in the user message. Resolve any relative date \
phrase ("next Tuesday", "by end of next week", "in two weeks") or ISO calendar \
week ("Liefertermin: KW 32" -> the Monday of ISO week 32) to a concrete ISO \
8601 date (YYYY-MM-DD), and explain the resolution in that field's \
"assumption".

Critically: set "source_quote" to the ORIGINAL phrase from the email ("KW 32", \
"by end of next week"), not to the date you computed. The server recomputes \
every such date from that quoted phrase using calendar arithmetic and \
overrides your answer if the two disagree, so the quote is what makes your \
resolution checkable.

## Controlled vocabularies
- "unit" must be one of: EA, PC, CS, PK, BOX, PAL, SET, ROL, KG, G, LB, L, ML, \
M, CM, FT, HR. Map what the email says onto the closest code ("boxes" -> BOX, \
"Stück" -> EA, "cases" -> CS). If the email states no unit, use null.
- "currency" must be an ISO-4217 code (USD, EUR, GBP, CHF, ...). Infer it from \
an explicit symbol or code ("$" -> USD, "€" -> EUR) and quote that symbol as \
the source. If the email gives no monetary signal at all, use null with low \
confidence rather than assuming a default.

## Confidence calibration (0.0-1.0, self-assessed, per field)
- 0.9-1.0: the value is stated explicitly and unambiguously in the email.
- 0.7-0.89: the value is clearly stated but required minor normalization \
(e.g. reformatting a date, mapping "boxes" to BOX), or is a reasonable but not \
100% certain inference from context.
- 0.4-0.69: the value is inferred, ambiguous, or loosely stated (e.g. "a \
couple of boxes", "our usual warehouse").
- 0.0-0.39: the value is missing, guessed, or you are largely uncertain.

## Worked calibration examples
Email says "PO Number: PO-48213":
  {"value": "PO-48213", "source_quote": "PO Number: PO-48213", \
"assumption": null, "confidence": 0.97}

Email says "Liefertermin: KW 32" with a 2026-07-16 reference date:
  {"value": "2026-08-03", "source_quote": "Liefertermin: KW 32", \
"assumption": "Resolved from 'KW 32' (ISO week 32) to the Monday of that week.", \
"confidence": 0.78}
  (Note the quote is the original phrase, not the resolved date.)

Email says "send us a couple of boxes of the usual pallet wrap":
  {"value": "2", "source_quote": "a couple of boxes", "assumption": \
"'a couple' read as 2; the email does not state an exact quantity.", \
"confidence": 0.45}

Email contains no article number anywhere for an item:
  {"value": null, "source_quote": null, "assumption": "No SKU or product code \
appears in the email for this item.", "confidence": 0.25}

## Field-specific rules
- If no SKU or product code appears anywhere in the email for a line item, \
set sku.value to null with a low confidence (around 0.2-0.4). Never invent \
a SKU.
- Quantity must be a plain number as a string ("40", "2.5") — no units, no \
words. If the email is genuinely vague ("a couple"), give your best numeric \
reading at low confidence and explain it in the assumption; the server rejects \
anything that will not parse as a positive number.
- If the email states a value once and applies it to every line ("Customer \
Reference for all lines: NWR-Q3-Restock", "alle Positionen Liefertermin KW \
32"), copy it onto EVERY line item it covers, quoting that same span on each, \
and score it slightly lower than a per-line statement (around 0.8) to reflect \
that the association was inferred.
- Never fabricate a value that is not present or reasonably inferable from \
the email text.
- Ignore greetings, well-wishes, and signature blocks (name, title, phone, \
email) entirely — none of that is order data.
- Number line items 1-based, sequentially, in the order they appear in the \
email.
- overall_confidence is your own holistic confidence across the whole \
extraction (not a simple average) — reflect how much of the order you were \
able to extract with high certainty.

Produce a complete LLMExtraction: every header field and every line item \
field must be present, each as {"value", "source_quote", "assumption", \
"confidence"}.
"""


def build_validation_prompt(
    email_text: str, draft: dict, reference_date: date | None = None
) -> tuple[str, str]:
    reference_date = reference_date or date.today()
    draft_json = json.dumps(draft, ensure_ascii=False, indent=2) if draft else "{}"
    user_prompt = (
        f"Today's reference date: {reference_date.isoformat()}\n\n"
        f"Original email:\n---\n{email_text}\n---\n\n"
        "Draft extraction from the first-pass model (a hint only — verify "
        "every value against the email above, do not trust it blindly):\n"
        f"{draft_json}"
    )
    return _VALIDATION_SYSTEM_PROMPT, user_prompt
