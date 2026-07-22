import { useEffect, useId, useState } from "react";
import type { ConfidenceField } from "../api/types";
import { describeField, getEffectiveTier, getFieldStatus } from "../utils/confidence";
import { fieldLabelFor, fieldPathToDomId, type FieldPath } from "../utils/fieldPaths";
import { ConfidenceBadge } from "./ConfidenceBadge";
import styles from "./EditableCell.module.css";

interface EditableCellProps {
  path: FieldPath;
  field: ConfidenceField;
  onChange: (path: FieldPath, value: string) => void;
  onRevert: (path: FieldPath) => void;
  onConfirm: (path: FieldPath, confirmed: boolean) => void;
  /** Reports which field the user is looking at, so the email panel can
   * highlight the span this value was read from. */
  onActivate: (path: FieldPath | null) => void;
  readOnly?: boolean;
  errorMessage?: string;
}

export function EditableCell({
  path,
  field,
  onChange,
  onRevert,
  onConfirm,
  onActivate,
  readOnly = false,
  errorMessage,
}: EditableCellProps) {
  const [isEditing, setIsEditing] = useState(false);
  const [draft, setDraft] = useState(field.value ?? "");
  const tier = getEffectiveTier(field);
  const status = getFieldStatus(field);
  const label = fieldLabelFor(path);
  const reasons = describeField(field);
  const detailsId = useId();

  useEffect(() => {
    setDraft(field.value ?? "");
  }, [field.value]);

  function commit() {
    setIsEditing(false);
    const trimmed = draft.trim();
    if (trimmed !== (field.value ?? "")) {
      onChange(path, trimmed);
    }
  }

  function cancel() {
    setDraft(field.value ?? "");
    setIsEditing(false);
  }

  // Screen readers get the field name, the value, how the value got there and
  // how sure the model was — previously they got the value alone, with no way
  // to tell a 97% PO number from a 25% guess.
  const spokenValue = field.value ? field.value : "empty";
  const spokenStatus =
    status === "edited"
      ? "corrected by you"
      : status === "confirmed"
        ? "confirmed by you"
        : `model confidence ${Math.round(field.confidence * 100)} percent`;
  const accessibleName = `${label}: ${spokenValue}, ${spokenStatus}`;

  const showDetails =
    Boolean(field.assumption) || reasons.length > 0 || Boolean(errorMessage) || status === "edited";

  return (
    <div
      id={fieldPathToDomId(path)}
      className={`${styles.cell} ${tier !== "green" ? styles[tier] : ""} ${
        status !== "model" ? styles.resolved : ""
      }`}
      onMouseEnter={() => onActivate(path)}
      onMouseLeave={() => onActivate(null)}
      onFocus={() => onActivate(path)}
      onBlur={(e) => {
        // Only clear when focus leaves the cell entirely — moving between the
        // value button and its confirm/revert controls stays on this field.
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) onActivate(null);
      }}
    >
      <div className={styles.row}>
        {isEditing ? (
          // eslint-disable-next-line jsx-a11y/no-autofocus
          <input
            autoFocus
            data-field-control
            className={styles.input}
            value={draft}
            aria-label={`Edit ${label}`}
            aria-describedby={showDetails ? detailsId : undefined}
            onChange={(e) => setDraft(e.target.value)}
            onBlur={commit}
            onKeyDown={(e) => {
              if (e.key === "Enter") commit();
              if (e.key === "Escape") cancel();
            }}
          />
        ) : (
          <button
            type="button"
            data-field-control
            className={styles.valueButton}
            title={readOnly ? undefined : "Click to edit"}
            aria-label={accessibleName}
            aria-describedby={showDetails ? detailsId : undefined}
            disabled={readOnly}
            onClick={() => setIsEditing(true)}
          >
            <span className={styles.value}>
              {field.value || <em className={styles.empty}>empty</em>}
            </span>
          </button>
        )}
        <ConfidenceBadge field={field} />
      </div>

      {!isEditing && (
        <div className={styles.details}>
          {/* Only prose lives under detailsId — aria-describedby reads its whole
              subtree, so the action buttons below are deliberately outside it. */}
          <div id={detailsId} className={styles.descriptions}>
            {errorMessage && <p className={styles.error}>{errorMessage}</p>}

            {field.assumption && <p className={styles.assumption}>{field.assumption}</p>}

            {reasons.map((reason) => (
              <p key={reason} className={styles.reason}>
                {reason}
              </p>
            ))}

            {status === "edited" && (
              <p className={styles.original}>
                <span className={styles.originalValue}>
                  was: {field.originalValue || "empty"}
                </span>
              </p>
            )}
          </div>

          {!readOnly && (
            <div className={styles.actions}>
              {status === "edited" && (
                <button type="button" className={styles.linkButton} onClick={() => onRevert(path)}>
                  revert
                </button>
              )}

              {/* A correct-but-low-confidence value needs a way through that
                  isn't "retype it identically". The affirmation is sent as
                  confirmed_fields and recorded on the ERP push. */}
              {tier === "red" && status === "model" && (
                <button
                  type="button"
                  className={styles.confirmButton}
                  onClick={() => onConfirm(path, true)}
                >
                  Confirm as correct
                </button>
              )}

              {status === "confirmed" && (
                <button
                  type="button"
                  className={styles.linkButton}
                  onClick={() => onConfirm(path, false)}
                >
                  undo confirmation
                </button>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
