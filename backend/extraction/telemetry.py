"""Per-stage timing/token telemetry for the two-stage extraction pipeline.

Each LLM stage hands back a StageMetrics alongside its payload so the pipeline
can persist (and the review UI can show) where the time and tokens actually
went. For a two-provider pipeline the draft-vs-validation split is the whole
point of the architecture, and without this it is measured nowhere.

Telemetry is never load-bearing: every helper here swallows its own errors, so
a change in an SDK's response shape degrades to `None` rather than failing an
extraction that otherwise succeeded.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Optional


@dataclass
class StageMetrics:
    """One LLM call's cost and outcome. Serialized onto ExtractedOrder.stage_metrics."""

    stage: str  # "draft" | "validation"
    model: str
    latency_ms: int
    ok: bool = True
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    attempts: int = 1
    error: Optional[str] = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def usage_tokens(response: Any) -> tuple[Optional[int], Optional[int]]:
    """Pulls (prompt_tokens, completion_tokens) off any OpenAI-shaped response."""
    try:
        usage = getattr(response, "usage", None)
        if usage is None:
            return None, None
        return getattr(usage, "prompt_tokens", None), getattr(usage, "completion_tokens", None)
    except Exception:  # pragma: no cover - telemetry must never break extraction
        return None, None
