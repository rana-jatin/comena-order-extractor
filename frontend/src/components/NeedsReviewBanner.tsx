import type { ExtractedOrder } from "../api/types";
import { getEffectiveTier, type ConfidenceTier } from "../utils/confidence";
import { fieldLabelFor, iterateFields, scrollToField, type FieldPath } from "../utils/fieldPaths";
import styles from "./NeedsReviewBanner.module.css";

interface NeedsReviewBannerProps {
  order: ExtractedOrder;
}

const TIER_GLYPHS: Record<Exclude<ConfidenceTier, "green">, string> = { amber: "◐", red: "!" };

interface FlaggedField {
  path: FieldPath;
  tier: Exclude<ConfidenceTier, "green">;
}

interface FlaggedGroup {
  title: string;
  fields: FlaggedField[];
}

/** Groups flagged fields by where they live, so a reviewer sees "Line 2 has
 * three problems" rather than a flat wall of chips. */
function groupFlagged(fields: FlaggedField[]): FlaggedGroup[] {
  const groups = new Map<string, FlaggedField[]>();

  for (const entry of fields) {
    const lineMatch = entry.path.match(/^line_items\[(\d+)\]/);
    const title = lineMatch ? `Line ${Number(lineMatch[1]) + 1}` : "Order header";
    const existing = groups.get(title);
    if (existing) existing.push(entry);
    else groups.set(title, [entry]);
  }

  return [...groups].map(([title, groupFields]) => ({ title, fields: groupFields }));
}

// Recomputed live from current (possibly-edited) field state on every render
// — the initial needs_review array from the API only seeds the highlight,
// it is never read directly here.
export function NeedsReviewBanner({ order }: NeedsReviewBannerProps) {
  const flagged = iterateFields(order)
    .map((entry) => ({ path: entry.path, tier: getEffectiveTier(entry.field) }))
    .filter((entry): entry is FlaggedField => entry.tier !== "green");

  if (flagged.length === 0) {
    return (
      <div className={`${styles.banner} ${styles.clear}`} role="status">
        <p className={styles.clearText}>
          <span aria-hidden="true">✓</span> All fields resolved — nothing left to review.
        </p>
      </div>
    );
  }

  const blocking = flagged.filter((entry) => entry.tier === "red").length;

  return (
    <div className={styles.banner} role="status">
      <p className={styles.heading}>
        {flagged.length} field{flagged.length === 1 ? "" : "s"} need review
        {blocking > 0 && <span className={styles.blocking}> · {blocking} blocking the push</span>}
      </p>

      <div className={styles.groups}>
        {groupFlagged(flagged).map((group) => (
          <div key={group.title} className={styles.group}>
            <span className={styles.groupTitle}>{group.title}</span>
            <ul className={styles.list}>
              {group.fields.map(({ path, tier }) => (
                <li key={path}>
                  <button
                    type="button"
                    className={`${styles.item} ${tier === "amber" ? styles.amber : ""}`}
                    onClick={() => scrollToField(path)}
                  >
                    <span aria-hidden="true">{TIER_GLYPHS[tier]}</span>
                    {fieldLabelFor(path)}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </div>
  );
}
