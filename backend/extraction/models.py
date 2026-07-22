from django.db import models


class ExtractedOrder(models.Model):
    """One run of the extraction pipeline for a pasted email.

    extracted_json stores the exact structured payload returned to the
    frontend (order_header, line_items, overall_confidence, needs_review,
    annotations) and is the authority the push endpoint validates against:
    extraction/validators.py diffs a submitted payload against this row to
    decide which fields a human actually changed, rather than trusting the
    client's own claim about that.
    """

    raw_email = models.TextField()
    extracted_json = models.JSONField()
    model_used = models.CharField(max_length=150, blank=True)
    # Per-stage latency/token telemetry — see extraction/telemetry.py. For a
    # two-provider pipeline the draft-vs-validation split is the interesting
    # number, and it is measured nowhere else.
    stage_metrics = models.JSONField(default=list, blank=True)
    # Whole-order consistency findings from extraction/audit.py.
    warnings = models.JSONField(default=list, blank=True)
    # The date relative dates were resolved against, so an extraction stays
    # reproducible and explainable after the day it was run.
    reference_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"ExtractedOrder #{self.pk} ({self.created_at:%Y-%m-%d %H:%M})"


class ERPPush(models.Model):
    """Record of a (mock) push to the ERP, including the exact payload sent.

    `payload` is the server-resolved payload, not the client's submission: the
    confidence scores and edited flags in it are the ones validators.py derived
    from the stored extraction, so the audit record reflects what the server
    concluded rather than what the caller asserted.
    """

    order = models.ForeignKey(
        ExtractedOrder,
        related_name="erp_pushes",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    erp_order_id = models.CharField(max_length=32)
    payload = models.JSONField()
    # Field paths a human actually changed during review, derived server-side.
    edited_fields = models.JSONField(default=list, blank=True)
    pushed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-pushed_at"]

    def __str__(self) -> str:
        return self.erp_order_id
