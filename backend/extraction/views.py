import secrets

from django.conf import settings
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import ERPPush, ExtractedOrder
from .openai_client import (
    ExtractionConfigError,
    ExtractionError,
    ExtractionRefused,
    ExtractionUnavailable,
)
from .payloads import build_extraction_payload, storage_subset
from .pipeline import extract_order
from .serializers import (
    EmailExtractRequestSerializer,
    ERPPushRequestSerializer,
    ERPPushResponseSerializer,
    ExtractResponseSerializer,
)
from .validators import validate_push_payload

# Extraction failures are not all the same kind of problem, and the status code
# should say which: a refusal is about this email, a misconfiguration is about
# this server, and an outage is about waiting and trying again.
_ERROR_STATUS = {
    ExtractionRefused: 422,
    ExtractionConfigError: 500,
    ExtractionUnavailable: 503,
}


def _extraction_error_response(exc: ExtractionError) -> Response:
    """Returns the user-safe message; technical detail only when DEBUG is on.

    The raw exception used to be interpolated straight into `detail` and
    rendered verbatim in the UI, which showed users SDK internals and told
    them nothing actionable.
    """
    body = {"detail": exc.user_message}
    if settings.DEBUG:
        body["debug"] = str(exc)
    return Response(body, status=_ERROR_STATUS.get(type(exc), 502))


class ExtractView(APIView):
    def post(self, request):
        req = EmailExtractRequestSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        email_text = req.validated_data["email_text"]
        reference_date = req.validated_data.get("reference_date")

        try:
            result = extract_order(email_text, reference_date)
        except ExtractionError as exc:
            return _extraction_error_response(exc)

        payload = build_extraction_payload(result)
        order = ExtractedOrder.objects.create(
            raw_email=email_text,
            extracted_json=storage_subset(payload),
            model_used=result.models_used,
            stage_metrics=payload["stage_metrics"],
            warnings=result.warnings,
            reference_date=result.reference_date,
        )

        response_payload = {"id": order.id, "created_at": order.created_at, **payload}
        return Response(ExtractResponseSerializer(response_payload).data, status=201)


class ERPPushView(APIView):
    def post(self, request):
        req = ERPPushRequestSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        data = req.validated_data

        order = ExtractedOrder.objects.filter(pk=data["extraction_id"]).first()
        if order is None:
            return Response(
                {"errors": [{"field": "extraction_id", "message": "Extraction not found."}]},
                status=400,
            )

        existing = order.erp_pushes.first()
        if existing is not None:
            # One extraction, one ERP order. Without this, double-clicking the
            # push button creates two orders for the same email.
            return Response(
                {
                    "detail": "This extraction has already been pushed to the ERP.",
                    "erp_order_id": existing.erp_order_id,
                    "pushed_at": existing.pushed_at,
                },
                status=409,
            )

        validation = validate_push_payload(data, order.extracted_json)
        if not validation.ok:
            return Response({"errors": validation.errors}, status=400)

        push = ERPPush.objects.create(
            order=order,
            erp_order_id=f"ERP-{secrets.randbelow(1_000_000):06d}",
            payload=validation.payload,
            edited_fields=validation.edited_fields,
        )

        return Response(
            ERPPushResponseSerializer(
                {
                    "erp_order_id": push.erp_order_id,
                    "pushed_at": push.pushed_at,
                    "edited_fields": validation.edited_fields,
                    "confirmed_fields": validation.confirmed_fields,
                }
            ).data,
            status=201,
        )
