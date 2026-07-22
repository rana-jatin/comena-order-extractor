import { useMemo } from "react";
import type { ApiError } from "../api/client";
import type { ApiErrorDetail, ErpPushResponse, ExtractedOrder } from "../api/types";
import type { ExtractionStage } from "../hooks/useExtraction";
import { humanizeFieldPath, scrollToField, type FieldPath } from "../utils/fieldPaths";
import { ExtractionProgress } from "./ExtractionProgress";
import { ExtractionSummary } from "./ExtractionSummary";
import { LineItemsTable } from "./LineItemsTable";
import { NeedsReviewBanner } from "./NeedsReviewBanner";
import { OrderHeaderTable } from "./OrderHeaderTable";
import { PushSuccess } from "./PushSuccess";
import { PushToErpButton } from "./PushToErpButton";
import styles from "./ReviewPanel.module.css";

interface ReviewPanelProps {
  order: ExtractedOrder | null;
  extracting: boolean;
  stage: ExtractionStage;
  onFieldChange: (path: FieldPath, value: string) => void;
  onFieldRevert: (path: FieldPath) => void;
  onFieldConfirm: (path: FieldPath, confirmed: boolean) => void;
  onFieldActivate: (path: FieldPath | null) => void;
  hasBlockingRedFields: boolean;
  blockingFields: FieldPath[];
  pushing: boolean;
  pushed: boolean;
  pushResult: ErpPushResponse | null;
  pushError: ApiError | null;
  pushFieldErrors: ApiErrorDetail[];
  onPush: () => void;
  onStartOver: () => void;
}

export function ReviewPanel({
  order,
  extracting,
  stage,
  onFieldChange,
  onFieldRevert,
  onFieldConfirm,
  onFieldActivate,
  hasBlockingRedFields,
  blockingFields,
  pushing,
  pushed,
  pushResult,
  pushError,
  pushFieldErrors,
  onPush,
  onStartOver,
}: ReviewPanelProps) {
  const fieldErrors = useMemo(
    () => Object.fromEntries(pushFieldErrors.map((entry) => [entry.field, entry.message])),
    [pushFieldErrors],
  );

  if (extracting) {
    return (
      <div className={styles.panel}>
        <h2 className={styles.heading}>Review</h2>
        <ExtractionProgress stage={stage} />
      </div>
    );
  }

  if (!order) {
    return (
      <div className={styles.panel}>
        <h2 className={styles.heading}>Review</h2>
        <div className={styles.empty}>
          <p className={styles.emptyTitle}>Nothing to review yet</p>
          <p className={styles.emptyBody}>
            Pick a sample email or paste your own, then hit Extract. Two models read it, the server
            checks their work, and anything uncertain lands here for you to resolve before it
            reaches the ERP.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className={styles.panel}>
      <h2 className={styles.heading}>Review</h2>

      <ExtractionSummary order={order} />

      {!pushed && <NeedsReviewBanner order={order} />}

      <div className={styles.section}>
        <p className={styles.sectionLabel}>Order header</p>
        <OrderHeaderTable
          header={order.order_header}
          onChange={onFieldChange}
          onRevert={onFieldRevert}
          onConfirm={onFieldConfirm}
          onActivate={onFieldActivate}
          readOnly={pushed}
          fieldErrors={fieldErrors}
        />
      </div>

      <div className={styles.section}>
        <p className={styles.sectionLabel}>Line items</p>
        <LineItemsTable
          lineItems={order.line_items}
          onChange={onFieldChange}
          onRevert={onFieldRevert}
          onConfirm={onFieldConfirm}
          onActivate={onFieldActivate}
          readOnly={pushed}
          fieldErrors={fieldErrors}
        />
      </div>

      <div className={styles.footer}>
        {pushed && pushResult ? (
          <PushSuccess result={pushResult} onStartOver={onStartOver} />
        ) : (
          <>
            <PushToErpButton disabled={hasBlockingRedFields} pushing={pushing} onClick={onPush} />

            {hasBlockingRedFields && !pushError && (
              <span className={styles.gateNote}>
                Resolve {blockingFields.length} blocked field
                {blockingFields.length === 1 ? "" : "s"} first —{" "}
                <button
                  type="button"
                  className={styles.jumpLink}
                  onClick={() => scrollToField(blockingFields[0])}
                >
                  go to {humanizeFieldPath(blockingFields[0])}
                </button>
              </span>
            )}

            {pushError && (
              <span className={styles.pushError} role="alert">
                {pushError.message}
              </span>
            )}
          </>
        )}
      </div>
    </div>
  );
}
