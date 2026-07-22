import type { ConfidenceField } from "../api/types";
import { getBadgeLabel, getEffectiveTier, getFieldStatus } from "../utils/confidence";
import styles from "./ConfidenceBadge.module.css";

interface ConfidenceBadgeProps {
  field: ConfidenceField;
}

/** A glyph per tier so the distinction survives without color.
 *
 * The percentage already carries the information for a sighted user reading
 * carefully, but the amber/red split was otherwise signalled by hue alone. */
const TIER_GLYPHS = { green: "✓", amber: "◐", red: "!" } as const;

export function ConfidenceBadge({ field }: ConfidenceBadgeProps) {
  const tier = getEffectiveTier(field);
  const status = getFieldStatus(field);
  const label = getBadgeLabel(field);

  const title =
    status === "edited"
      ? `Corrected by a reviewer. The model reported ${Math.round(field.confidence * 100)}%.`
      : status === "confirmed"
        ? `Confirmed correct by a reviewer. The model reported ${Math.round(field.confidence * 100)}%.`
        : `Model confidence: ${Math.round(field.confidence * 100)}%`;

  return (
    <span className={`${styles.badge} ${styles[tier]}`} title={title}>
      <span className={styles.glyph} aria-hidden="true">
        {TIER_GLYPHS[tier]}
      </span>
      {label}
    </span>
  );
}
