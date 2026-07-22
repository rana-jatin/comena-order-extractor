import type { ApiError } from "../api/client";
import styles from "./ErrorNotice.module.css";

interface ErrorNoticeProps {
  error: ApiError;
  onRetry?: () => void;
}

/** Guidance per failure kind, keyed by the status the backend chose.
 *
 * The server already sends a user-safe `detail`; this adds the "so what do I
 * do now" half, which a message alone can't carry. */
const RECOVERY_HINTS: Record<number, string> = {
  0: "Start the backend with `python manage.py runserver`, then try again.",
  422: "Try a different email — this one was declined rather than failing.",
  500: "Check GROQ_API_KEY and OPENAI_API_KEY in backend/.env, then restart the server.",
  503: "The provider was busy after several retries. Waiting a few seconds usually clears it.",
};

/**
 * A failure used to render as one line of red text containing the raw SDK
 * exception, with no way to recover except clicking Extract again and hoping.
 */
export function ErrorNotice({ error, onRetry }: ErrorNoticeProps) {
  const hint = RECOVERY_HINTS[error.status];

  return (
    <div className={styles.notice} role="alert">
      <div className={styles.body}>
        <p className={styles.message}>{error.message}</p>
        {hint && <p className={styles.hint}>{hint}</p>}

        {error.debug && (
          <details className={styles.details}>
            <summary>Technical detail</summary>
            <pre className={styles.debug}>{error.debug}</pre>
          </details>
        )}
      </div>

      {onRetry && (
        <button type="button" className="secondary-button" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}
