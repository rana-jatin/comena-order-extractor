"""Fast, best-effort draft extraction via Groq.

This is deliberately non-authoritative: on ANY failure (network error, bad
JSON, rate limit, missing API key) draft_extract() logs a warning and returns
`None` rather than raising. Groq being flaky or unavailable must never break
the demo — extraction/openai_client.py can always proceed with an empty draft
and re-derive everything from the original email.

The raw JSON is coerced through the DraftOrder schema before it goes anywhere.
Previously it was passed straight from json.loads() into the validation prompt,
which meant a malformed or hallucinated shape was interpolated into the
authoritative pass verbatim. A typed draft is also what lets
extraction/reconcile.py diff the two models' reads of the email field by field.
"""

from __future__ import annotations

import json
import logging
import os
import time
from typing import Optional, Tuple

from groq import Groq
from pydantic import ValidationError

from .prompts import build_draft_prompt
from .schemas import DraftOrder
from .telemetry import StageMetrics, usage_tokens

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "llama-3.3-70b-versatile"
STAGE = "draft"

# The draft is on the critical path but never essential — cap how long a slow
# provider is allowed to delay the authoritative pass behind it.
REQUEST_TIMEOUT_SECONDS = 20.0


def get_model() -> str:
    return os.environ.get("GROQ_MODEL", DEFAULT_MODEL)


def draft_extract(email_text: str) -> Tuple[Optional[DraftOrder], StageMetrics]:
    """Returns (draft or None, metrics). Never raises."""
    model = get_model()
    started = time.monotonic()

    def elapsed_ms() -> int:
        return int((time.monotonic() - started) * 1000)

    try:
        client = Groq(timeout=REQUEST_TIMEOUT_SECONDS, max_retries=0)
        system_prompt, user_prompt = build_draft_prompt(email_text)
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        content = response.choices[0].message.content
        raw = json.loads(content) if content else {}
        if not isinstance(raw, dict):
            raise ValueError(f"Draft response was {type(raw).__name__}, expected a JSON object.")

        draft = DraftOrder.model_validate(raw)
        prompt_tokens, completion_tokens = usage_tokens(response)
        return draft, StageMetrics(
            stage=STAGE,
            model=model,
            latency_ms=elapsed_ms(),
            ok=True,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )

    except ValidationError as exc:
        logger.warning("Groq draft did not match DraftOrder; continuing without a draft.", exc_info=True)
        return None, StageMetrics(
            stage=STAGE, model=model, latency_ms=elapsed_ms(), ok=False, error=f"invalid draft shape: {exc.error_count()} error(s)"
        )
    except Exception as exc:
        logger.warning("Groq draft extraction failed; continuing without a draft.", exc_info=True)
        return None, StageMetrics(
            stage=STAGE, model=model, latency_ms=elapsed_ms(), ok=False, error=type(exc).__name__
        )
