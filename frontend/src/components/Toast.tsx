import { useEffect } from "react";
import type { ErpPushResponse } from "../api/types";
import styles from "./Toast.module.css";

interface ToastProps {
  result: ErpPushResponse;
  onDismiss: () => void;
}

const AUTO_DISMISS_MS = 6000;

export function Toast({ result, onDismiss }: ToastProps) {
  const pushedAt = new Date(result.pushed_at).toLocaleString();

  // The same information now lives permanently in the review panel footer, so
  // the toast is a notification rather than the only record of the push — it
  // can safely dismiss itself.
  useEffect(() => {
    const timer = window.setTimeout(onDismiss, AUTO_DISMISS_MS);
    return () => window.clearTimeout(timer);
  }, [onDismiss]);

  return (
    <div className={styles.toast} role="status">
      <div>
        <p className={styles.title}>Pushed to ERP — {result.erp_order_id}</p>
        <p className={styles.body}>{pushedAt}</p>
      </div>
      <button type="button" className={styles.close} onClick={onDismiss} aria-label="Dismiss">
        ✕
      </button>
    </div>
  );
}
