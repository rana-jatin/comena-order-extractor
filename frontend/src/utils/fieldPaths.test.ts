import { describe, expect, it } from "vitest";
import type { ConfidenceField, ExtractedOrder } from "../api/types";
import {
  collectConfirmedPaths,
  confirmFieldByPath,
  fieldLabelFor,
  humanizeFieldPath,
  iterateFields,
  revertFieldByPath,
  setFieldByPath,
} from "./fieldPaths";

function field(value: string | null, confidence = 0.9): ConfidenceField {
  return {
    value,
    source_quote: value,
    assumption: null,
    confidence,
    annotation: {
      grounded: "verified",
      draft_agreement: "agree",
      draft_value: null,
      date_check: null,
      quantity_check: null,
      notes: [],
    },
  };
}

function order(): ExtractedOrder {
  return {
    id: 1,
    created_at: "2026-07-16T10:00:00Z",
    order_header: {
      customer_name: field("Acme Corp"),
      po_number: field("PO-1", 0.3),
      requested_ship_to: field("123 Main St"),
      order_date: field("2026-07-14"),
      currency: field("USD"),
    },
    line_items: [
      {
        line_no: 1,
        sku: field("SKU-001"),
        description: field("Widget"),
        quantity: field("10"),
        unit: field("EA"),
        requested_delivery_date: field("2026-08-01"),
        customer_ref: field("REF-1"),
      },
    ],
    overall_confidence: 0.8,
    needs_review: [],
    warnings: [],
    stage_metrics: [],
    reference_date: "2026-07-16",
    draft_available: true,
  };
}

describe("iterateFields", () => {
  it("walks every scored field in display order", () => {
    const paths = iterateFields(order()).map((entry) => entry.path);

    expect(paths).toHaveLength(11);
    expect(paths[0]).toBe("order_header.customer_name");
    expect(paths).toContain("line_items[0].requested_delivery_date");
  });
});

describe("humanizeFieldPath", () => {
  it.each([
    ["order_header.po_number", "PO Number"],
    ["line_items[0].sku", "Line 1 · SKU"],
    ["line_items[2].requested_delivery_date", "Line 3 · Delivery Date"],
  ])("renders %s as %s", (path, expected) => {
    expect(humanizeFieldPath(path)).toBe(expected);
  });

  it("falls back to the raw path rather than throwing", () => {
    expect(humanizeFieldPath("something.unexpected")).toBe("something.unexpected");
  });
});

describe("fieldLabelFor", () => {
  it("names a field the same way everywhere it appears", () => {
    expect(fieldLabelFor("line_items[3].quantity")).toBe("Qty");
    expect(fieldLabelFor("order_header.requested_ship_to")).toBe("Ship To");
  });
});

describe("setFieldByPath", () => {
  it("sets the value and marks the field edited", () => {
    const next = setFieldByPath(order(), "order_header.po_number", "PO-CORRECTED");
    const updated = next.order_header.po_number;

    expect(updated.value).toBe("PO-CORRECTED");
    expect(updated.edited).toBe(true);
  });

  it("keeps the model's original value and confidence for the audit trail", () => {
    const next = setFieldByPath(order(), "order_header.po_number", "PO-CORRECTED");
    const updated = next.order_header.po_number;

    expect(updated.originalValue).toBe("PO-1");
    expect(updated.confidence).toBe(0.3);
  });

  it("does not mutate the order it was given", () => {
    const original = order();
    setFieldByPath(original, "order_header.po_number", "PO-CORRECTED");

    expect(original.order_header.po_number.value).toBe("PO-1");
    expect(original.order_header.po_number.edited).toBeUndefined();
  });

  it("updates line items by index without touching their siblings", () => {
    const next = setFieldByPath(order(), "line_items[0].quantity", "40");

    expect(next.line_items[0].quantity.value).toBe("40");
    expect(next.line_items[0].sku.value).toBe("SKU-001");
  });

  it("treats typing the original value back in as an un-edit", () => {
    let next = setFieldByPath(order(), "order_header.po_number", "PO-CORRECTED");
    next = setFieldByPath(next, "order_header.po_number", "PO-1");

    expect(next.order_header.po_number.edited).toBe(false);
    expect(next.order_header.po_number.value).toBe("PO-1");
  });

  it("stores an emptied field as null rather than an empty string", () => {
    const next = setFieldByPath(order(), "order_header.po_number", "   ");
    expect(next.order_header.po_number.value).toBeNull();
  });

  it("ignores a path that matches nothing", () => {
    const original = order();
    expect(setFieldByPath(original, "nonsense", "x")).toBe(original);
  });
});

describe("revertFieldByPath", () => {
  it("restores the model's value and clears the review state", () => {
    let next = setFieldByPath(order(), "order_header.po_number", "PO-CORRECTED");
    next = revertFieldByPath(next, "order_header.po_number");

    expect(next.order_header.po_number.value).toBe("PO-1");
    expect(next.order_header.po_number.edited).toBe(false);
    expect(next.order_header.po_number.originalValue).toBeNull();
  });

  it("leaves an untouched field alone", () => {
    const next = revertFieldByPath(order(), "order_header.customer_name");
    expect(next.order_header.customer_name.value).toBe("Acme Corp");
  });
});

describe("confirmFieldByPath / collectConfirmedPaths", () => {
  it("collects only fields confirmed without being edited", () => {
    let next = confirmFieldByPath(order(), "order_header.po_number", true);
    next = confirmFieldByPath(next, "line_items[0].sku", true);
    next = setFieldByPath(next, "line_items[0].sku", "SKU-CHANGED");

    // sku was edited afterwards, so it is a correction, not a confirmation.
    expect(collectConfirmedPaths(next)).toEqual(["order_header.po_number"]);
  });

  it("can be undone", () => {
    let next = confirmFieldByPath(order(), "order_header.po_number", true);
    next = confirmFieldByPath(next, "order_header.po_number", false);

    expect(collectConfirmedPaths(next)).toEqual([]);
  });
});
