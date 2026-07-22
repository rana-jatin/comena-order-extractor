import { useEffect, useMemo, useRef, useState } from "react";
import type { ApiError } from "../api/client";
import { segmentEmail } from "../utils/quotes";
import { ErrorNotice } from "./ErrorNotice";
import { SampleEmailButtons } from "./SampleEmailButtons";
import styles from "./EmailPanel.module.css";

interface EmailPanelProps {
  emailText: string;
  onEmailTextChange: (text: string) => void;
  extracting: boolean;
  extractError: ApiError | null;
  onExtract: () => void;
  /** The quote to highlight — the source span of whichever field is active. */
  activeQuote: string | null;
  /** True once an extraction exists: the panel becomes a reference document. */
  reviewing: boolean;
  editingEmail: boolean;
  onEditEmail: () => void;
}

export function EmailPanel({
  emailText,
  onEmailTextChange,
  extracting,
  extractError,
  onExtract,
  activeQuote,
  reviewing,
  editingEmail,
  onEditEmail,
}: EmailPanelProps) {
  const [activeSampleId, setActiveSampleId] = useState<string | null>(null);
  const markRef = useRef<HTMLElement | null>(null);

  const segments = useMemo(
    () => (reviewing && !editingEmail ? segmentEmail(emailText, activeQuote) : []),
    [reviewing, editingEmail, emailText, activeQuote],
  );

  // Bring the highlighted span into view when the reviewer moves between
  // fields — a long email would otherwise highlight something off-screen.
  useEffect(() => {
    markRef.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [activeQuote]);

  const showDocument = reviewing && !editingEmail;

  return (
    <div className={styles.panel}>
      <div className={styles.headingRow}>
        <h2 className={styles.heading}>Customer email</h2>
        {showDocument && (
          <button type="button" className={styles.editLink} onClick={onEditEmail}>
            Edit
          </button>
        )}
      </div>
      <p className={styles.subheading}>
        {showDocument
          ? "Hover or focus a field on the right to highlight where it came from."
          : "Paste a raw order email, or try one of the samples below."}
      </p>

      {!showDocument && (
        <SampleEmailButtons
          activeId={activeSampleId}
          onSelect={(body, id) => {
            onEmailTextChange(body);
            setActiveSampleId(id);
          }}
        />
      )}

      {showDocument ? (
        <div className={styles.document} tabIndex={0} role="region" aria-label="Source email">
          {segments.map((segment, index) =>
            segment.highlighted ? (
              <mark
                key={index}
                ref={markRef}
                className={styles.mark}
              >
                {segment.text}
              </mark>
            ) : (
              <span key={index}>{segment.text}</span>
            ),
          )}
        </div>
      ) : (
        <textarea
          className={styles.textarea}
          placeholder="Paste the customer's order email here..."
          value={emailText}
          aria-label="Customer order email"
          onChange={(e) => {
            onEmailTextChange(e.target.value);
            setActiveSampleId(null);
          }}
        />
      )}

      <div className={styles.footer}>
        <button
          type="button"
          className="primary-button"
          disabled={extracting || !emailText.trim()}
          onClick={onExtract}
        >
          {extracting ? "Extracting…" : reviewing ? "Re-extract" : "Extract"}
        </button>
      </div>

      {extractError && <ErrorNotice error={extractError} onRetry={onExtract} />}
    </div>
  );
}
