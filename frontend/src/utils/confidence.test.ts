import { describe, expect, it } from "vitest";
import type { ConfidenceField } from "../api/types";
import {
  countTiers,
  describeField,
  getBadgeLabel,
  getConfidenceTier,
  getEffectiveTier,
  getFieldStatus,
} from "./confidence";

function field(overrides: Partial<ConfidenceField> = {}): ConfidenceField {
  return {
    value: "PO-1",
    source_quote: "PO Number: PO-1",
    assumption: null,
    confidence: 0.9,
    annotation: {
      grounded: "verified",
      draft_agreement: "agree",
      draft_value: null,
      date_check: null,
      quantity_check: null,
      notes: [],
    },
    ...overrides,
  };
}

describe("getConfidenceTier", () => {
  it.each([
    [1, "green"],
    [0.85, "green"],
    [0.849, "amber"],
    [0.7, "amber"],
    [0.699, "red"],
    [0, "red"],
  ])("maps %s to %s", (confidence, expected) => {
    expect(getConfidenceTier(confidence)).toBe(expected);
  });
});

describe("getEffectiveTier", () => {
  it("uses the raw confidence for an untouched field", () => {
    expect(getEffectiveTier(field({ confidence: 0.3 }))).toBe("red");
  });

  it("treats an edited field as resolved regardless of the model's score", () => {
    expect(getEffectiveTier(field({ confidence: 0.1, edited: true }))).toBe("green");
  });

  it("treats a confirmed field as resolved", () => {
    expect(getEffectiveTier(field({ confidence: 0.1, confirmed: true }))).toBe("green");
  });

  it("preserves the original confidence rather than rewriting it", () => {
    const edited = field({ confidence: 0.1, edited: true });
    expect(edited.confidence).toBe(0.1);
  });
});

describe("getFieldStatus", () => {
  it("reports edited and confirmed separately — they are different claims", () => {
    expect(getFieldStatus(field())).toBe("model");
    expect(getFieldStatus(field({ edited: true }))).toBe("edited");
    expect(getFieldStatus(field({ confirmed: true }))).toBe("confirmed");
  });

  it("prefers edited when a field was confirmed and then changed", () => {
    expect(getFieldStatus(field({ edited: true, confirmed: true }))).toBe("edited");
  });
});

describe("getBadgeLabel", () => {
  it("rounds the model's confidence to a whole percent", () => {
    expect(getBadgeLabel(field({ confidence: 0.876 }))).toBe("88%");
  });

  it("names the review action when there was one", () => {
    expect(getBadgeLabel(field({ edited: true }))).toBe("edited");
    expect(getBadgeLabel(field({ confirmed: true }))).toBe("confirmed");
  });
});

describe("describeField", () => {
  it("explains a failed grounding check", () => {
    const reasons = describeField(
      field({ annotation: { ...field().annotation, grounded: "not_found" } }),
    );
    expect(reasons.join(" ")).toContain("fabricated");
  });

  it("surfaces what the other model read instead", () => {
    const reasons = describeField(
      field({
        annotation: { ...field().annotation, draft_agreement: "disagree", draft_value: "PO-9" },
      }),
    );
    expect(reasons.join(" ")).toContain("PO-9");
  });

  it("says nothing when every check passed", () => {
    expect(describeField(field())).toEqual([]);
  });
});

describe("countTiers", () => {
  it("counts by effective tier, so resolved fields stop counting as problems", () => {
    const counts = countTiers([
      field({ confidence: 0.95 }),
      field({ confidence: 0.75 }),
      field({ confidence: 0.2 }),
      field({ confidence: 0.2, edited: true }),
    ]);

    expect(counts).toEqual({ green: 2, amber: 1, red: 1, total: 4 });
  });
});
