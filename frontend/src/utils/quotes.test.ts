import { describe, expect, it } from "vitest";
import { locateQuote, segmentEmail } from "./quotes";

const EMAIL = `Subject: Purchase Order #PO-48213

PO Number: PO-48213
Ship To: 4400 Distribution
Way, Columbus OH
`;

describe("locateQuote", () => {
  it("finds an exact span", () => {
    const range = locateQuote(EMAIL, "PO Number: PO-48213");
    expect(EMAIL.slice(range!.start, range!.end)).toBe("PO Number: PO-48213");
  });

  it("finds a span the model re-typed in a different case", () => {
    const range = locateQuote(EMAIL, "po number: po-48213");
    expect(EMAIL.slice(range!.start, range!.end)).toBe("PO Number: PO-48213");
  });

  it("finds a span whose line break the model collapsed into a space", () => {
    const range = locateQuote(EMAIL, "4400 Distribution Way, Columbus OH");
    expect(range).not.toBeNull();
    expect(EMAIL.slice(range!.start, range!.end)).toContain("4400 Distribution");
  });

  it("returns null when the quote genuinely is not there", () => {
    expect(locateQuote(EMAIL, "PO Number: PO-99999")).toBeNull();
  });

  it.each([null, undefined, "", "   "])("returns null for %s", (quote) => {
    expect(locateQuote(EMAIL, quote)).toBeNull();
  });
});

describe("segmentEmail", () => {
  it("splits the email around the located quote", () => {
    const segments = segmentEmail(EMAIL, "PO Number: PO-48213");
    const highlighted = segments.filter((segment) => segment.highlighted);

    expect(highlighted).toHaveLength(1);
    expect(highlighted[0].text).toBe("PO Number: PO-48213");
    expect(segments.map((segment) => segment.text).join("")).toBe(EMAIL);
  });

  it("returns the whole email unhighlighted when there is no quote", () => {
    expect(segmentEmail(EMAIL, null)).toEqual([{ text: EMAIL, highlighted: false }]);
  });

  it("never drops or duplicates text", () => {
    const segments = segmentEmail(EMAIL, "Columbus OH");
    expect(segments.map((segment) => segment.text).join("")).toBe(EMAIL);
  });
});
