# Comena Order Extractor

A demo of the core loop behind Comena (YC S25): turn a raw customer order
email into structured, ERP-ready data, with a human reviewing anything
uncertain before it's pushed. Built to be run end-to-end and recorded in
about 60 seconds — not a production system.

## Architecture

```
email text
   |
   v
POST /api/extract (Django + DRF)
   |
   +--> Groq (llama-3.3-70b-versatile) - fast draft JSON extraction
   |    (best-effort; coerced through the DraftOrder schema, and on any
   |    failure the pipeline continues without it - Groq being down must
   |    never break the demo)
   |
   v
   OpenAI (gpt-5.6, structured outputs) - authoritative validation pass:
   reads the original email + the Groq draft, returns a schema-guaranteed
   LLMExtraction where every field carries a value, the verbatim email span
   it came from, any assumption, and a self-reported confidence
   |
   v
   deterministic checks, in order (extraction/pipeline.py):
     clamp       scores outside [0,1] forced into range
     dates       "KW 32" / "end of next week" recomputed with calendar math
     quantities  anything that won't parse as a positive number is flagged
     grounding   each source_quote matched against the email text
     reconcile   the two providers' independent reads are diffed
     audit       line numbering, duplicate SKUs, overall_confidence
   |
   v
server recomputes needs_review, persists ExtractedOrder, returns JSON
   |
   v
React review UI (confidence badges, provenance highlighting, inline edits)
   |
   v
POST /api/erp/push -> validated against the stored extraction -> mock ERP
order ID + timestamp
```

**Why two LLM providers.** A fast/cheap model produces a draft, and a stronger
model does the authoritative, schema-guaranteed pass. But the draft is not just
a scaffold that gets thrown away: `extraction/reconcile.py` diffs it against the
final extraction field by field, and anywhere the two models read the same span
differently, confidence is capped so a human looks at it. Two independent reads
disagreeing is a signal about how hard the email was, and it's free.

**Why every field has to quote its evidence.** A self-reported confidence score
is the model's opinion of its own work, and a confidently hallucinated SKU
arrives at 0.95 looking exactly like a correct one. Requiring a verbatim
`source_quote` per field and then checking that quote against the email
(`extraction/grounding.py`) is a test the model cannot author: if the span it
cited isn't in the email, the value didn't come from the email. The same quote
is what the UI highlights for provenance, and what the date resolver re-reads to
redo the calendar arithmetic itself.

## What this demonstrates for Comena

- **Email -> structured order**: an LLM pipeline turns unstructured,
  bilingual (English/German) email text into a fixed schema an ERP can
  consume, with controlled vocabularies for unit and currency.
- **Checkable confidence, not just reported confidence**: every value is
  grounded against the source email, every resolved date is recomputed with
  `date.fromisocalendar`, every quantity must parse as a number, and the two
  providers are cross-checked. Each of those can only ever lower a score —
  a failed check casts doubt on the model's self-assessment, it never
  manufactures certainty on its behalf.
- **Human-in-the-loop review**: nothing gets pushed silently. Fields below a
  confidence threshold, or resolved from an assumption, are flagged with a
  plain-English reason, and hovering one highlights the exact span of the
  email it was read from.
- **A real approval gate**: the push endpoint validates against the stored
  extraction rather than against the request body. Confidence comes from
  storage, and whether a human touched a field is derived by diffing the
  submitted value against what the model produced — so a client cannot assert
  its own approval. A correct-but-low-confidence value clears the gate by
  being explicitly confirmed, which is recorded on the push.
- **ERP handoff**: a validated payload is pushed and a real-looking order
  ID + timestamp comes back, once per extraction.

## Setup

### Backend

```
cd backend
python -m venv .venv
.venv\Scripts\activate        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env        # macOS/Linux: cp .env.example .env
# then edit .env and set GROQ_API_KEY and OPENAI_API_KEY
python manage.py migrate
python manage.py runserver
```

Backend runs at `http://localhost:8000`.

### Frontend

```
cd frontend
npm install
npm run dev
```

Frontend runs at `http://localhost:5173` (CORS is already configured on the
backend for this origin).

### Running the tests

```
cd backend && pytest          # 136 tests
cd frontend && npm test       # 46 tests
```

All extraction/pipeline/push tests mock the Groq and OpenAI clients — no
network calls, no API keys required to run the suite. The frontend suite runs
in node with no DOM, covering the pure logic: tier rules, immutable field
updates, quote location, value comparison.

## Environment variables (`backend/.env`)

| Variable | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | — | Required for the draft extraction pass |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | Groq model used for the draft |
| `OPENAI_API_KEY` | — | Required for the authoritative validation pass |
| `OPENAI_MODEL` | `gpt-5.6` | OpenAI model used for structured output |

If `OPENAI_MODEL` names a model the API key can't reach, extraction fails
immediately with a message naming the model and the variable to change, rather
than retrying three times and reporting a timeout.

## API notes

`POST /api/extract` accepts an optional `reference_date` (`YYYY-MM-DD`). It is
what relative dates resolve against, so pinning it makes an extraction
reproducible rather than dependent on the server's clock. The response carries
per-stage telemetry (`stage_metrics`: model, latency, tokens, attempts) so the
cost split between the two providers is visible in the UI.

`POST /api/erp/push` requires `extraction_id` and reads *values only* from the
payload. Confidence, edited flags and evidence in the request body are ignored
— see `extraction/validators.py`. Pushing the same extraction twice returns
`409` with the existing ERP order ID instead of creating a duplicate.

## Database note

Models use `django.db.models.JSONField` and otherwise standard field types
throughout (`CharField`, `TextField`, `DateTimeField`, `DateField`,
`ForeignKey`) — no SQLite-only tricks. The demo runs on SQLite (via Python's
built-in JSON1 support) for zero-setup, but the schema is Postgres-compatible
as-is; swap `DATABASES` in `backend/config/settings.py` for a Postgres
connection and nothing else needs to change.

## Try it

The UI ships with 5 sample emails covering the interesting edge cases:

1. A clean English PO with explicit SKUs and quantities.
2. A German order ("Bestellung") with `Liefertermin: KW 32` (ISO week,
   resolved to a concrete date — and recomputed server-side to check the
   model's arithmetic) and umlauts.
3. An English email with no SKUs at all — only product descriptions.
4. Ambiguous quantities ("a couple of boxes") and a relative delivery date
   ("by end of next week").
5. A multi-item order mixing several of the above, plus a chatty
   greeting/signature the model has to ignore.

Click a sample, hit **Extract**, then review: the summary strip gives you the
top-line confidence and where the time went, flagged fields explain *why*
they're flagged, and hovering any field highlights its source span in the email.
Correct anything wrong, confirm anything that's right but under-scored, then
**Push to ERP**.
