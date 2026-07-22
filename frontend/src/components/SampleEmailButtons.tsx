import { SAMPLE_EMAILS } from "../data/sampleEmails";
import styles from "./SampleEmailButtons.module.css";

interface SampleEmailButtonsProps {
  activeId: string | null;
  onSelect: (body: string, id: string) => void;
}

export function SampleEmailButtons({ activeId, onSelect }: SampleEmailButtonsProps) {
  return (
    <div className={styles.list}>
      {SAMPLE_EMAILS.map((sample) => {
        const descriptionId = `sample-${sample.id}-description`;
        return (
          <button
            key={sample.id}
            type="button"
            className={`${styles.button} ${activeId === sample.id ? styles.active : ""}`}
            // `title` alone reaches neither keyboard nor touch users, so the
            // description is also exposed as a proper accessible description.
            title={sample.description}
            aria-describedby={descriptionId}
            aria-pressed={activeId === sample.id}
            onClick={() => onSelect(sample.body, sample.id)}
          >
            {sample.label}
            <span id={descriptionId} className="visually-hidden">
              {sample.description}
            </span>
          </button>
        );
      })}
    </div>
  );
}
