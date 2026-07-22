"""Orchestrates the extraction pipeline: Groq draft -> OpenAI validation -> checks.

This module is the single seam extraction/views.py depends on, and the
single seam test_extract_view.py mocks — everything about *how* the
extraction happens (which providers, in what order, error handling) is
encapsulated here.

The two LLM calls produce a candidate answer. Everything after them is
deterministic and exists to make that answer checkable rather than merely
plausible:

  clamp        scores the model reported outside [0,1] are forced into range
  dates        relative/ISO-week dates are recomputed with calendar arithmetic
  quantities   anything that will not parse as a positive number is flagged
  grounding    each value's quoted evidence is matched against the email
  reconcile    the two providers' independent reads are diffed
  audit        whole-order consistency, and overall_confidence is recomputed

Order matters in exactly two places: `audit` runs last because it derives
overall_confidence from the field scores every earlier check may have demoted,
and `clamp` runs first because every later threshold comparison assumes the
range holds. The checks only ever lower confidence (see
confidence.cap_confidence) — a failed check can cast doubt on the model's
self-assessment, never manufacture extra certainty on its behalf.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import List

from . import audit, dates, erp_codes, grounding, groq_client, openai_client, reconcile
from .annotations import AnnotationMap
from .confidence import clamp_confidences
from .schemas import LLMExtraction
from .telemetry import StageMetrics


@dataclass
class ExtractionResult:
    """Everything one run of the pipeline produced, ready to be persisted."""

    extraction: LLMExtraction
    annotations: AnnotationMap
    stage_metrics: List[StageMetrics] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    reference_date: date = None  # type: ignore[assignment]
    draft_available: bool = False

    @property
    def models_used(self) -> str:
        return "+".join(f"{metric.stage}:{metric.model}" for metric in self.stage_metrics)


def extract_order(email_text: str, reference_date: date | None = None) -> ExtractionResult:
    reference_date = reference_date or date.today()

    draft, draft_metrics = groq_client.draft_extract(email_text)  # best-effort; never raises
    extraction, validation_metrics = openai_client.validate_extraction(  # authoritative; may raise
        email_text, draft, reference_date
    )

    annots = AnnotationMap()
    warnings: List[str] = []

    warnings.extend(clamp_confidences(extraction))
    dates.apply(extraction, reference_date, annots)
    warnings.extend(erp_codes.check_quantities(extraction, annots))
    warnings.extend(grounding.apply(extraction, email_text, annots))
    warnings.extend(reconcile.apply(extraction, draft, annots))
    warnings.extend(audit.apply(extraction, annots))

    return ExtractionResult(
        extraction=extraction,
        annotations=annots,
        stage_metrics=[draft_metrics, validation_metrics],
        warnings=warnings,
        reference_date=reference_date,
        draft_available=draft is not None,
    )
