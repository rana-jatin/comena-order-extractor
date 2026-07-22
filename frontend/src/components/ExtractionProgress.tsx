import type { ExtractionStage } from "../hooks/useExtraction";
import styles from "./ExtractionProgress.module.css";

interface ExtractionProgressProps {
  stage: ExtractionStage;
}

const STAGES: Array<{ id: ExtractionStage; label: string; detail: string }> = [
  { id: "draft", label: "Drafting", detail: "fast first pass (Groq)" },
  { id: "validation", label: "Validating", detail: "structured pass (OpenAI)" },
  { id: "checks", label: "Checking", detail: "grounding, dates, agreement" },
];

/**
 * Replaces the dead air during a multi-second, two-model extraction.
 *
 * The whole right-hand panel used to keep saying "Extract an email to see the
 * structured order here" while two sequential LLM calls ran, with a button
 * label as the only feedback. A skeleton gives the wait a shape, and naming the
 * stages shows the pipeline the README leads with actually happening.
 */
export function ExtractionProgress({ stage }: ExtractionProgressProps) {
  const activeIndex = STAGES.findIndex((entry) => entry.id === stage);

  return (
    <div className={styles.container}>
      <ol className={styles.stages} aria-label="Extraction progress">
        {STAGES.map((entry, index) => {
          const state = index < activeIndex ? "done" : index === activeIndex ? "active" : "pending";
          return (
            <li key={entry.id} className={`${styles.stage} ${styles[state]}`}>
              <span className={styles.marker} aria-hidden="true">
                {state === "done" ? "✓" : index + 1}
              </span>
              <span className={styles.stageText}>
                <span className={styles.stageLabel}>{entry.label}</span>
                <span className={styles.stageDetail}>{entry.detail}</span>
              </span>
            </li>
          );
        })}
      </ol>

      <div className={styles.skeleton} aria-hidden="true">
        <div className={`${styles.bar} ${styles.barWide}`} />
        <div className={styles.bar} />
        <div className={`${styles.bar} ${styles.barNarrow}`} />
        <div className={styles.gap} />
        <div className={`${styles.bar} ${styles.barWide}`} />
        <div className={styles.bar} />
        <div className={styles.bar} />
        <div className={`${styles.bar} ${styles.barNarrow}`} />
      </div>
    </div>
  );
}
