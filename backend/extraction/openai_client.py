"""Authoritative structured-output extraction pass via OpenAI.

Unlike groq_client.draft_extract, failures here ARE fatal — this is the
step that guarantees a schema-valid LLMExtraction, so if it fails there is
nothing trustworthy to return to the frontend.

Failures are not all alike, though, and the distinction is what this module
adds. A rate limit or a dropped connection is worth retrying; a bad API key or
a model name the account can't reach will fail identically forever and should
say so immediately instead of burning three attempts and reporting a timeout.
Errors also carry a `user_message` separate from their technical detail, so the
API can tell a user something useful without pasting an SDK exception into the
response body.
"""

from __future__ import annotations

import logging
import os
import time
from datetime import date
from typing import Optional, Tuple

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    NotFoundError,
    OpenAI,
    OpenAIError,
    PermissionDeniedError,
    RateLimitError,
)

from .prompts import build_validation_prompt
from .schemas import DraftOrder, LLMExtraction
from .telemetry import StageMetrics, usage_tokens

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "gpt-5.6"
STAGE = "validation"

MAX_ATTEMPTS = 3
BACKOFF_BASE_SECONDS = 0.5
REQUEST_TIMEOUT_SECONDS = 60.0

# Worth another attempt: the request was fine, the service transiently wasn't.
_TRANSIENT_ERRORS = (APIConnectionError, APITimeoutError, RateLimitError, InternalServerError)

# Never worth retrying: identical requests will fail identically until a human
# changes the key, the model name, or the schema.
_CONFIGURATION_ERRORS = (
    AuthenticationError,
    PermissionDeniedError,
    NotFoundError,
    BadRequestError,
)


class ExtractionError(Exception):
    """Raised when the OpenAI validation pass fails or returns no usable output.

    `user_message` is safe to show a user; str(exc) carries the technical detail
    for logs and for DEBUG-only API output.
    """

    default_user_message = "The extraction service could not complete this request."

    def __init__(self, detail: str, user_message: Optional[str] = None):
        super().__init__(detail)
        self.user_message = user_message or self.default_user_message


class ExtractionConfigError(ExtractionError):
    """A misconfiguration (bad key, unavailable model). Retrying will not help."""

    default_user_message = "The extraction service is misconfigured. Check the server logs."


class ExtractionUnavailable(ExtractionError):
    """The provider was unreachable or rate-limited after every retry."""

    default_user_message = (
        "The extraction service is temporarily unavailable. Please try again in a moment."
    )


class ExtractionRefused(ExtractionError):
    """Raised when the model declines to process the email (safety refusal)."""

    default_user_message = "The model declined to process this email."


def get_model() -> str:
    return os.environ.get("OPENAI_MODEL", DEFAULT_MODEL)


def _config_error_message(exc: Exception, model: str) -> str:
    if isinstance(exc, NotFoundError):
        return (
            f"Model {model!r} is not available to this API key. Set OPENAI_MODEL in backend/.env "
            "to a model your account can reach."
        )
    if isinstance(exc, (AuthenticationError, PermissionDeniedError)):
        return "OPENAI_API_KEY is missing, invalid, or lacks access to this model."
    return f"The request was rejected by the API: {exc}"


def validate_extraction(
    email_text: str, draft: Optional[DraftOrder], reference_date: date
) -> Tuple[LLMExtraction, StageMetrics]:
    """Runs the authoritative pass. Returns (extraction, metrics) or raises ExtractionError."""
    model = get_model()
    draft_payload = draft.model_dump(exclude_none=True) if draft is not None else {}
    system_prompt, user_prompt = build_validation_prompt(email_text, draft_payload, reference_date)

    started = time.monotonic()

    def elapsed_ms() -> int:
        return int((time.monotonic() - started) * 1000)

    last_transient: Optional[Exception] = None

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            # Client construction is inside the try too: a missing OPENAI_API_KEY
            # raises here, and it must surface as a handled extraction failure,
            # not as an unhandled 500. max_retries=0 keeps this loop the only
            # retry mechanism, so the attempt count in telemetry is truthful.
            client = OpenAI(timeout=REQUEST_TIMEOUT_SECONDS, max_retries=0)
            completion = client.chat.completions.parse(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                response_format=LLMExtraction,
            )

            message = completion.choices[0].message
            if getattr(message, "refusal", None):
                raise ExtractionRefused(f"Model refused: {message.refusal}")
            if message.parsed is None:
                raise ExtractionError(
                    "OpenAI returned no parsed structured output.",
                    "The extraction service returned an unreadable response.",
                )

            prompt_tokens, completion_tokens = usage_tokens(completion)
            return message.parsed, StageMetrics(
                stage=STAGE,
                model=model,
                latency_ms=elapsed_ms(),
                ok=True,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                attempts=attempt,
            )

        except _CONFIGURATION_ERRORS as exc:
            raise ExtractionConfigError(
                f"OpenAI rejected the request ({type(exc).__name__}): {exc}",
                _config_error_message(exc, model),
            ) from exc

        except _TRANSIENT_ERRORS as exc:
            last_transient = exc
            if attempt < MAX_ATTEMPTS:
                delay = BACKOFF_BASE_SECONDS * (2 ** (attempt - 1))
                logger.warning(
                    "OpenAI validation attempt %s/%s failed (%s); retrying in %.1fs.",
                    attempt, MAX_ATTEMPTS, type(exc).__name__, delay,
                )
                time.sleep(delay)
                continue

        except ExtractionError:
            raise

        except APIStatusError as exc:
            raise ExtractionError(
                f"OpenAI returned HTTP {exc.status_code}: {exc}",
                "The extraction service returned an error.",
            ) from exc

        except OpenAIError as exc:
            # Covers client construction failures, e.g. a missing API key.
            raise ExtractionConfigError(
                f"OpenAI client error: {exc}",
                "OPENAI_API_KEY is missing or invalid on the server.",
            ) from exc

        except Exception as exc:
            raise ExtractionError(f"Unexpected extraction failure: {exc}") from exc

    raise ExtractionUnavailable(
        f"OpenAI validation failed after {MAX_ATTEMPTS} attempts: {last_transient}"
    )
