import type {
  ConfidenceField,
  ExtractedOrder,
  LineItemFieldName,
  OrderHeaderFieldName,
} from "../api/types";

// Path convention matches backend/extraction/confidence.py's compute_needs_review():
// "order_header.po_number", "line_items[0].sku".
export type FieldPath = string;

const HEADER_FIELD_NAMES: OrderHeaderFieldName[] = [
  "customer_name",
  "po_number",
  "requested_ship_to",
  "order_date",
  "currency",
];

const LINE_ITEM_FIELD_NAMES: LineItemFieldName[] = [
  "sku",
  "description",
  "quantity",
  "unit",
  "requested_delivery_date",
  "customer_ref",
];

/** Display names, shared by the tables, the review chips and the aria labels so
 * a field is called the same thing everywhere it appears. */
export const FIELD_LABELS: Record<string, string> = {
  customer_name: "Customer",
  po_number: "PO Number",
  requested_ship_to: "Ship To",
  order_date: "Order Date",
  currency: "Currency",
  sku: "SKU",
  description: "Description",
  quantity: "Qty",
  unit: "Unit",
  requested_delivery_date: "Delivery Date",
  customer_ref: "Customer Ref",
};

export interface FieldEntry {
  path: FieldPath;
  field: ConfidenceField;
}

/** Every editable field in the order, in display order — the single place
 * that walks the whole order shape (banner, push-gate, and field lookup all
 * build on this instead of re-deriving their own traversal). */
export function iterateFields(order: ExtractedOrder): FieldEntry[] {
  const entries: FieldEntry[] = HEADER_FIELD_NAMES.map((name) => ({
    path: `order_header.${name}`,
    field: order.order_header[name],
  }));

  order.line_items.forEach((item, index) => {
    for (const name of LINE_ITEM_FIELD_NAMES) {
      entries.push({ path: `line_items[${index}].${name}`, field: item[name] });
    }
  });

  return entries;
}

export function fieldPathToDomId(path: FieldPath): string {
  return `field-${path.replace(/[.[\]]/g, "-").replace(/-+/g, "-").replace(/-$/, "")}`;
}

const HEADER_PATH_RE = /^order_header\.(\w+)$/;
const LINE_ITEM_PATH_RE = /^line_items\[(\d+)\]\.(\w+)$/;

/** "line_items[0].requested_delivery_date" -> "Line 1 · Delivery Date".
 *
 * The review chips used to render raw paths, which leaked the internal address
 * format into the app's primary review affordance. */
export function humanizeFieldPath(path: FieldPath): string {
  const headerMatch = path.match(HEADER_PATH_RE);
  if (headerMatch) return FIELD_LABELS[headerMatch[1]] ?? headerMatch[1];

  const lineMatch = path.match(LINE_ITEM_PATH_RE);
  if (lineMatch) {
    const label = FIELD_LABELS[lineMatch[2]] ?? lineMatch[2];
    return `Line ${Number(lineMatch[1]) + 1} · ${label}`;
  }

  return path;
}

export function fieldLabelFor(path: FieldPath): string {
  const name = path.split(".").pop() ?? path;
  return FIELD_LABELS[name] ?? name;
}

function updateFieldAt(
  order: ExtractedOrder,
  path: FieldPath,
  update: (field: ConfidenceField) => ConfidenceField,
): ExtractedOrder {
  const headerMatch = path.match(HEADER_PATH_RE);
  if (headerMatch) {
    const key = headerMatch[1] as OrderHeaderFieldName;
    return {
      ...order,
      order_header: { ...order.order_header, [key]: update(order.order_header[key]) },
    };
  }

  const lineMatch = path.match(LINE_ITEM_PATH_RE);
  if (lineMatch) {
    const index = Number(lineMatch[1]);
    const key = lineMatch[2] as LineItemFieldName;
    return {
      ...order,
      line_items: order.line_items.map((item, i) =>
        i === index ? { ...item, [key]: update(item[key]) } : item,
      ),
    };
  }

  return order;
}

/** Immutably sets a field's value and marks it edited. The original value and
 * confidence are both preserved — editing marks a field resolved, it doesn't
 * retroactively change what the model said or how sure it was, and the reviewer
 * can still see (and restore) what they replaced. */
export function setFieldByPath(
  order: ExtractedOrder,
  path: FieldPath,
  value: string,
): ExtractedOrder {
  return updateFieldAt(order, path, (field) => {
    const originalValue = field.edited ? (field.originalValue ?? null) : field.value;
    const next = value.trim() === "" ? null : value;

    // Typing the original value back in is an un-edit, not an edit — otherwise
    // the field would stay marked as reviewed while holding the model's answer.
    if (next === originalValue) {
      return { ...field, value: next, edited: false, confirmed: false, originalValue: null };
    }

    return { ...field, value: next, edited: true, confirmed: false, originalValue };
  });
}

/** Restores the model's original value and clears the review state. */
export function revertFieldByPath(order: ExtractedOrder, path: FieldPath): ExtractedOrder {
  return updateFieldAt(order, path, (field) =>
    field.edited
      ? { ...field, value: field.originalValue ?? null, edited: false, originalValue: null }
      : field,
  );
}

/** Marks a low-confidence value as checked-and-correct without changing it. */
export function confirmFieldByPath(
  order: ExtractedOrder,
  path: FieldPath,
  confirmed: boolean,
): ExtractedOrder {
  return updateFieldAt(order, path, (field) => ({ ...field, confirmed }));
}

/** The paths sent as `confirmed_fields` on push, where the server records them. */
export function collectConfirmedPaths(order: ExtractedOrder): FieldPath[] {
  return iterateFields(order)
    .filter(({ field }) => field.confirmed && !field.edited)
    .map(({ path }) => path);
}

export function scrollToField(path: FieldPath): void {
  const el = document.getElementById(fieldPathToDomId(path));
  if (!el) return;
  el.scrollIntoView({ behavior: "smooth", block: "center" });
  el.classList.add("field-flash");
  window.setTimeout(() => el.classList.remove("field-flash"), 1200);
  el.querySelector<HTMLElement>("[data-field-control]")?.focus();
}
