from rest_framework import serializers


class EmailExtractRequestSerializer(serializers.Serializer):
    email_text = serializers.CharField(trim_whitespace=False, allow_blank=False)
    # Pinning the reference date makes relative-date resolution ("by end of next
    # week") reproducible and testable instead of quietly depending on the
    # server's clock. Defaults to today when omitted.
    reference_date = serializers.DateField(required=False, allow_null=True)


# ---------------------------------------------------------------------------
# Extraction response
# ---------------------------------------------------------------------------


class FieldAnnotationSerializer(serializers.Serializer):
    """What the server's deterministic checks concluded about a field.

    Produced by extraction/grounding.py, reconcile.py, dates.py and
    erp_codes.py — never by the model. See extraction/annotations.py.
    """

    grounded = serializers.CharField(allow_null=True, required=False)
    draft_agreement = serializers.CharField(allow_null=True, required=False)
    draft_value = serializers.CharField(allow_null=True, required=False)
    date_check = serializers.CharField(allow_null=True, required=False)
    quantity_check = serializers.CharField(allow_null=True, required=False)
    notes = serializers.ListField(child=serializers.CharField(), required=False)


class ConfidenceFieldSerializer(serializers.Serializer):
    """One scored field as the review UI receives it."""

    value = serializers.CharField(allow_null=True, allow_blank=True, required=False)
    source_quote = serializers.CharField(allow_null=True, allow_blank=True, required=False)
    assumption = serializers.CharField(allow_null=True, allow_blank=True, required=False)
    confidence = serializers.FloatField(min_value=0.0, max_value=1.0)
    annotation = FieldAnnotationSerializer(required=False)


class OrderHeaderSerializer(serializers.Serializer):
    customer_name = ConfidenceFieldSerializer()
    po_number = ConfidenceFieldSerializer()
    requested_ship_to = ConfidenceFieldSerializer()
    order_date = ConfidenceFieldSerializer()
    currency = ConfidenceFieldSerializer()


class LineItemSerializer(serializers.Serializer):
    line_no = serializers.IntegerField()
    sku = ConfidenceFieldSerializer()
    description = ConfidenceFieldSerializer()
    quantity = ConfidenceFieldSerializer()
    unit = ConfidenceFieldSerializer()
    requested_delivery_date = ConfidenceFieldSerializer()
    customer_ref = ConfidenceFieldSerializer()


class StageMetricsSerializer(serializers.Serializer):
    stage = serializers.CharField()
    model = serializers.CharField()
    latency_ms = serializers.IntegerField()
    ok = serializers.BooleanField()
    prompt_tokens = serializers.IntegerField(allow_null=True, required=False)
    completion_tokens = serializers.IntegerField(allow_null=True, required=False)
    attempts = serializers.IntegerField(required=False)
    error = serializers.CharField(allow_null=True, required=False)


class ExtractResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    created_at = serializers.DateTimeField()
    order_header = OrderHeaderSerializer()
    line_items = LineItemSerializer(many=True)
    overall_confidence = serializers.FloatField()
    needs_review = serializers.ListField(child=serializers.CharField())
    warnings = serializers.ListField(child=serializers.CharField())
    stage_metrics = StageMetricsSerializer(many=True)
    reference_date = serializers.DateField(allow_null=True)
    draft_available = serializers.BooleanField()


# ---------------------------------------------------------------------------
# ERP push request
# ---------------------------------------------------------------------------


class PushFieldSerializer(serializers.Serializer):
    """A field as submitted for push. Only `value` is read.

    Confidence, edited flags and evidence are intentionally NOT accepted from
    the client: they are re-derived from the stored extraction in
    extraction/validators.py. Sending them is harmless — DRF drops undeclared
    keys — but they have no effect, which is the point.
    """

    value = serializers.CharField(allow_null=True, allow_blank=True, required=False)


class PushOrderHeaderSerializer(serializers.Serializer):
    customer_name = PushFieldSerializer()
    po_number = PushFieldSerializer()
    requested_ship_to = PushFieldSerializer()
    order_date = PushFieldSerializer()
    currency = PushFieldSerializer()


class PushLineItemSerializer(serializers.Serializer):
    line_no = serializers.IntegerField(required=False)
    sku = PushFieldSerializer()
    description = PushFieldSerializer()
    quantity = PushFieldSerializer()
    unit = PushFieldSerializer()
    requested_delivery_date = PushFieldSerializer()
    customer_ref = PushFieldSerializer()


class ERPPushRequestSerializer(serializers.Serializer):
    # Required: the push is validated against the extraction it came from, so
    # there is nothing to validate against without it.
    extraction_id = serializers.IntegerField()
    order_header = PushOrderHeaderSerializer()
    line_items = PushLineItemSerializer(many=True)
    # Field paths the reviewer explicitly affirmed without changing. This is how
    # a correct-but-low-confidence value clears the gate, and it is recorded.
    confirmed_fields = serializers.ListField(child=serializers.CharField(), required=False)


class ERPPushResponseSerializer(serializers.Serializer):
    erp_order_id = serializers.CharField()
    pushed_at = serializers.DateTimeField()
    edited_fields = serializers.ListField(child=serializers.CharField())
    confirmed_fields = serializers.ListField(child=serializers.CharField())
