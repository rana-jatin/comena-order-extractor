import type { ExtractedOrder } from "../api/types";
import { countTiers, getConfidenceTier } from "../utils/confidence";
import { iterateFields } from "../utils/fieldPaths";
import styles from "./ExtractionSummary.module.css";

interface ExtractionSummaryProps {
  order: ExtractedOrder;
}

function formatLatency(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${ms}ms`;
}

/**
 * The top-line "how much should I trust this" strip.
 *
 * `overall_confidence` was previously returned by the API and rendered
 * nowhere, so the single best summary signal in the payload never reached the
 * person deciding whether to push. The per-stage timings come from the same
 * response and make the two-provider pipeline visible instead of merely
 * documented.
 */
export function ExtractionSummary({ order }: ExtractionSummaryProps) {
  const counts = countTiers(iterateFields(order).map((entry) => entry.field));
  const overallPercent = Math.round(order.overall_confidence * 100);
  const overallTier = getConfidenceTier(order.overall_confidence);

  return (
    <div className={styles.summary}>
      <div className={styles.headline}>
        <span className={`${styles.score} ${styles[overallTier]}`}>{overallPercent}%</span>
        <span className={styles.scoreLabel}>overall confidence</span>
      </div>

      <dl className={styles.counts}>
        <div className={styles.count}>
          <dt>Resolved</dt>
          <dd className={styles.green}>{counts.green}</dd>
        </div>
        <div className={styles.count}>
          <dt>To check</dt>
          <dd className={styles.amber}>{counts.amber}</dd>
        </div>
        <div className={styles.count}>
          <dt>Blocking</dt>
          <dd className={styles.red}>{counts.red}</dd>
        </div>
      </dl>

      <p className={styles.meta}>
        {order.stage_metrics.map((metric, index) => (
          <span key={metric.stage} className={styles.metaItem}>
            {index > 0 && <span aria-hidden="true"> · </span>}
            <span className={styles.stageName}>{metric.stage}</span>{" "}
            <span className={styles.stageModel}>{metric.model}</span>{" "}
            {metric.ok ? (
              formatLatency(metric.latency_ms)
            ) : (
              <span className={styles.stageFailed}>unavailable</span>
            )}
            {metric.attempts > 1 && ` (${metric.attempts} attempts)`}
          </span>
        ))}
        {order.reference_date && (
          <span className={styles.metaItem}>
            <span aria-hidden="true"> · </span>dates relative to {order.reference_date}
          </span>
        )}
      </p>

      {!order.draft_available && (
        <p className={styles.note}>
          The draft pass was unavailable, so cross-model agreement could not be checked on this
          extraction.
        </p>
      )}

      {order.warnings.length > 0 && (
        <details className={styles.warnings}>
          <summary>
            {order.warnings.length} consistency warning{order.warnings.length === 1 ? "" : "s"}
          </summary>
          <ul>
            {order.warnings.map((warning) => (
              <li key={warning}>{warning}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
