import type { ConfidenceField } from "../api/types";

// Mirrors backend/extraction/confidence.py exactly (RED_THRESHOLD / GREEN_THRESHOLD).
export const RED_THRESHOLD = 0.7;
export const GREEN_THRESHOLD = 0.85;

export type ConfidenceTier = "green" | "amber" | "red";

/** How a field reached its current state — distinct from its tier.
 *
 * "edited" and "confirmed" both clear the push gate, but they are different
 * claims ("I changed this" vs "I checked this and it was right") and the
 * server records them separately, so the UI shouldn't collapse them either. */
export type FieldStatus = "model" | "edited" | "confirmed";

export function getConfidenceTier(confidence: number): ConfidenceTier {
  if (confidence >= GREEN_THRESHOLD) return "green";
  if (confidence >= RED_THRESHOLD) return "amber";
  return "red";
}

export function getFieldStatus(field: ConfidenceField): FieldStatus {
  if (field.edited) return "edited";
  if (field.confirmed) return "confirmed";
  return "model";
}

// The single place tier is computed for a field. Editing or confirming a cell
// preserves the original confidence number (for audit honesty) but the field is
// treated as resolved — always call this instead of getConfidenceTier() directly
// when rendering a badge, checking the needs-review banner, or gating the push
// button.
export function getEffectiveTier(field: ConfidenceField): ConfidenceTier {
  return getFieldStatus(field) === "model" ? getConfidenceTier(field.confidence) : "green";
}

export function getBadgeLabel(field: ConfidenceField): string {
  const status = getFieldStatus(field);
  if (status === "edited") return "edited";
  if (status === "confirmed") return "confirmed";
  return `${Math.round(field.confidence * 100)}%`;
}

/**
 * Turns the server's checks into reviewer-facing sentences.
 *
 * The confidence number says how sure the model was; these say what the server
 * independently found out — which is the part a human can actually act on.
 */
export function describeField(field: ConfidenceField): string[] {
  const reasons: string[] = [];
  const annotation = field.annotation;
  if (!annotation) return reasons;

  if (annotation.grounded === "not_found") {
    reasons.push("The quoted evidence isn't in the email — this value may be fabricated.");
  } else if (annotation.grounded === "missing_quote") {
    reasons.push("The model gave no evidence for this value, so it couldn't be verified.");
  }

  if (annotation.draft_agreement === "disagree") {
    reasons.push(
      `The two models disagreed — the draft pass read this as "${annotation.draft_value}".`,
    );
  }

  if (annotation.date_check === "corrected") {
    reasons.push("The server recomputed this date from the quoted phrase and corrected it.");
  } else if (annotation.date_check === "verified") {
    reasons.push("The server recomputed this date from the quoted phrase and it matched.");
  }

  if (annotation.quantity_check === "unparseable") {
    reasons.push("This isn't a number yet — the ERP needs a concrete quantity.");
  }

  return reasons;
}

export interface TierCounts {
  green: number;
  amber: number;
  red: number;
  total: number;
}

export function countTiers(fields: ConfidenceField[]): TierCounts {
  const counts: TierCounts = { green: 0, amber: 0, red: 0, total: fields.length };
  for (const field of fields) {
    counts[getEffectiveTier(field)] += 1;
  }
  return counts;
}
