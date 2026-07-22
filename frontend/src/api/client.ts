import type {
  ApiErrorDetail,
  ApiErrorResponse,
  ErpPushResponse,
  ExtractedOrder,
  LineItem,
  OrderHeader,
} from "./types";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

/** Copy for the cases where the server has nothing more specific to say.
 *
 * The backend now returns a user-safe `detail` of its own, so this is a
 * fallback rather than the main path — but the UI must never end up rendering
 * a raw SDK exception, which is what it did before. */
const STATUS_FALLBACKS: Record<number, string> = {
  0: "Couldn't reach the backend. Is it running on " + API_BASE_URL + "?",
  400: "Some fields need attention before this can be submitted.",
  422: "The model declined to process this email.",
  500: "The server hit an error it couldn't recover from.",
  502: "The extraction service returned an error.",
  503: "The extraction service is busy. Try again in a moment.",
};

export class ApiError extends Error {
  status: number;
  details: ApiErrorResponse;
  /** Per-field errors from the push validator, for inline display. */
  fieldErrors: ApiErrorDetail[];
  /** Server-side technical detail, present only when the backend runs DEBUG. */
  debug?: string;

  constructor(status: number, details: ApiErrorResponse) {
    super(
      details.detail ??
        STATUS_FALLBACKS[status] ??
        `Request failed (${status}).`,
    );
    this.name = "ApiError";
    this.status = status;
    this.details = details;
    this.fieldErrors = details.errors ?? [];
    this.debug = details.debug;
  }
}

/** The extraction was already pushed. Not really an error — the UI shows the
 * existing ERP order rather than letting a second one be created. */
export class AlreadyPushedError extends ApiError {
  existing: { erp_order_id: string; pushed_at: string };

  constructor(details: ApiErrorResponse) {
    super(409, details);
    this.name = "AlreadyPushedError";
    this.existing = {
      erp_order_id: details.erp_order_id ?? "",
      pushed_at: details.pushed_at ?? new Date().toISOString(),
    };
  }
}

async function postJson<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    // A network-level failure has no status and no body; give it one so every
    // caller can treat failures uniformly.
    throw new ApiError(0, {});
  }

  const data = await response.json().catch(() => ({}));
  if (response.status === 409) {
    throw new AlreadyPushedError(data as ApiErrorResponse);
  }
  if (!response.ok) {
    throw new ApiError(response.status, data as ApiErrorResponse);
  }
  return data as T;
}

export function extractOrder(
  emailText: string,
  options: { referenceDate?: string; signal?: AbortSignal } = {},
): Promise<ExtractedOrder> {
  return postJson<ExtractedOrder>(
    "/api/extract",
    {
      email_text: emailText,
      ...(options.referenceDate ? { reference_date: options.referenceDate } : {}),
    },
    options.signal,
  );
}

/** What the push endpoint accepts: values only.
 *
 * Confidence and edited flags are deliberately not sent — the server re-derives
 * them by diffing against the stored extraction, because a gate that reads its
 * own verdict out of the request body isn't a gate. */
export interface PushToErpPayload {
  extraction_id: number;
  order_header: Record<string, { value: string | null }>;
  line_items: Array<Record<string, unknown>>;
  confirmed_fields: string[];
}

const HEADER_KEYS: Array<keyof OrderHeader> = [
  "customer_name",
  "po_number",
  "requested_ship_to",
  "order_date",
  "currency",
];

const LINE_ITEM_KEYS: Array<Exclude<keyof LineItem, "line_no">> = [
  "sku",
  "description",
  "quantity",
  "unit",
  "requested_delivery_date",
  "customer_ref",
];

export function buildPushPayload(order: ExtractedOrder, confirmedFields: string[]): PushToErpPayload {
  return {
    extraction_id: order.id,
    order_header: Object.fromEntries(
      HEADER_KEYS.map((key) => [key, { value: order.order_header[key].value }]),
    ),
    line_items: order.line_items.map((item) => ({
      line_no: item.line_no,
      ...Object.fromEntries(LINE_ITEM_KEYS.map((key) => [key, { value: item[key].value }])),
    })),
    confirmed_fields: confirmedFields,
  };
}

export function pushToErp(payload: PushToErpPayload): Promise<ErpPushResponse> {
  return postJson<ErpPushResponse>("/api/erp/push", payload);
}
