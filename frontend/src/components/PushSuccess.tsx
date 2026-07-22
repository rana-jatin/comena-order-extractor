import type { ErpPushResponse } from "../api/types";
import styles from "./PushSuccess.module.css";

interface PushSuccessProps {
  result: ErpPushResponse;
  onStartOver: () => void;
}

/**
 * The closing state of the whole flow.
 *
 * A successful push used to change nothing except raising a dismissable toast:
 * the panel stayed editable and the button stayed live, so a second click
 * created a second ERP order for the same email. Now the order becomes a
 * record, and the only thing left to do is start another one.
 */
export function PushSuccess({ result, onStartOver }: PushSuccessProps) {
  const reviewed = result.edited_fields.length + result.confirmed_fields.length;

  return (
    <div className={styles.success}>
      <div className={styles.text}>
        <p className={styles.title}>
          <span aria-hidden="true">✓</span> Pushed to ERP as{" "}
          <span className={styles.orderId}>{result.erp_order_id}</span>
        </p>
        <p className={styles.detail}>
          {new Date(result.pushed_at).toLocaleString()}
          {reviewed > 0 && (
            <>
              {" · "}
              {result.edited_fields.length} field
              {result.edited_fields.length === 1 ? "" : "s"} corrected
              {result.confirmed_fields.length > 0 &&
                `, ${result.confirmed_fields.length} confirmed`}
            </>
          )}
        </p>
      </div>

      <button type="button" className="secondary-button" onClick={onStartOver}>
        Extract another
      </button>
    </div>
  );
}
