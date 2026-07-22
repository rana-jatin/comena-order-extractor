// Mirrors backend/extraction/schemas.py + payloads.py + serializers.py.

/** What the server's deterministic checks concluded about a field.
 *
 * Produced by grounding.py / reconcile.py / dates.py / erp_codes.py — never by
 * the model. This is what lets the UI show *why* a confidence score is what it
 * is, instead of just how big the number is. */
export interface FieldAnnotation {
  grounded: "verified" | "not_found" | "missing_quote" | "no_value" | null;
  draft_agreement: "agree" | "disagree" | "absent" | null;
  draft_value: string | null;
  date_check: "verified" | "corrected" | null;
  quantity_check: "numeric" | "unparseable" | null;
  notes: string[];
}

export interface ConfidenceField {
  value: string | null;
  /** The verbatim email span this value came from. Drives provenance
   * highlighting in the email panel, and is what the server grounds against. */
  source_quote: string | null;
  assumption: string | null;
  confidence: number;
  annotation: FieldAnnotation;

  // --- Client-only review state -------------------------------------------
  // These never come from the server and are never trusted by it: the push
  // endpoint re-derives `edited` by diffing values against the stored
  // extraction. They exist so the UI can render review progress locally.
  edited?: boolean;
  /** The reviewer affirmed a low-confidence value without changing it. Sent as
   * `confirmed_fields` and recorded on the push. */
  confirmed?: boolean;
  originalValue?: string | null;
}

export interface OrderHeader {
  customer_name: ConfidenceField;
  po_number: ConfidenceField;
  requested_ship_to: ConfidenceField;
  order_date: ConfidenceField;
  currency: ConfidenceField;
}

export interface LineItem {
  line_no: number;
  sku: ConfidenceField;
  description: ConfidenceField;
  quantity: ConfidenceField;
  unit: ConfidenceField;
  requested_delivery_date: ConfidenceField;
  customer_ref: ConfidenceField;
}

export interface StageMetrics {
  stage: string;
  model: string;
  latency_ms: number;
  ok: boolean;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  attempts: number;
  error: string | null;
}

export interface ExtractedOrder {
  id: number;
  created_at: string;
  order_header: OrderHeader;
  line_items: LineItem[];
  overall_confidence: number;
  needs_review: string[];
  /** Whole-order consistency findings from audit.py. */
  warnings: string[];
  stage_metrics: StageMetrics[];
  reference_date: string | null;
  draft_available: boolean;
}

export interface ErpPushResponse {
  erp_order_id: string;
  pushed_at: string;
  edited_fields: string[];
  confirmed_fields: string[];
}

export interface ApiErrorDetail {
  field: string;
  message: string;
}

export interface ApiErrorResponse {
  errors?: ApiErrorDetail[];
  detail?: string;
  debug?: string;
  erp_order_id?: string;
  pushed_at?: string;
}

export type OrderHeaderFieldName = keyof OrderHeader;
export type LineItemFieldName = Exclude<keyof LineItem, "line_no">;
