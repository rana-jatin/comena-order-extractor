import { useMemo } from "react";
import { EmailPanel } from "./components/EmailPanel";
import { ReviewPanel } from "./components/ReviewPanel";
import { Toast } from "./components/Toast";
import { useExtraction } from "./hooks/useExtraction";
import { getEffectiveTier } from "./utils/confidence";
import { iterateFields } from "./utils/fieldPaths";

function App() {
  const {
    emailText,
    setEmailText,
    editingEmail,
    setEditingEmail,
    order,
    extracting,
    stage,
    extractError,
    extract,
    editField,
    revertField,
    confirmField,
    activeFieldPath,
    setActiveFieldPath,
    blockingFields,
    hasBlockingRedFields,
    pushing,
    pushed,
    pushResult,
    pushError,
    pushFieldErrors,
    push,
    toastVisible,
    dismissToast,
    startOver,
  } = useExtraction();

  // The source span of whichever field the reviewer is on, handed to the email
  // panel so it can highlight where the value actually came from.
  const activeQuote = useMemo(() => {
    if (!order || !activeFieldPath) return null;
    return (
      iterateFields(order).find((entry) => entry.path === activeFieldPath)?.field.source_quote ??
      null
    );
  }, [order, activeFieldPath]);

  // Sighted users see the panel change; without this, screen reader users get
  // no signal that a multi-second extraction finished or what it found.
  const announcement = useMemo(() => {
    if (extracting) return "Extracting the order from the email.";
    if (pushResult) return `Pushed to ERP as order ${pushResult.erp_order_id}.`;
    if (!order) return "";
    const flagged = iterateFields(order).filter(
      ({ field }) => getEffectiveTier(field) !== "green",
    ).length;
    return flagged === 0
      ? "Extraction complete. All fields look good."
      : `Extraction complete. ${flagged} field${flagged === 1 ? "" : "s"} need review.`;
  }, [extracting, order, pushResult]);

  return (
    <div className="app-shell">
      <header className="app-header">
        <h1>Comena Order Extractor</h1>
        <p>Email &rarr; structured order &rarr; human review &rarr; ERP handoff</p>
      </header>

      <div className="visually-hidden" role="status" aria-live="polite">
        {announcement}
      </div>

      <main className="app-grid">
        <section className="panel" aria-label="Source email">
          <EmailPanel
            emailText={emailText}
            onEmailTextChange={setEmailText}
            extracting={extracting}
            extractError={extractError}
            onExtract={extract}
            activeQuote={activeQuote}
            reviewing={order !== null}
            editingEmail={editingEmail}
            onEditEmail={() => setEditingEmail(true)}
          />
        </section>

        <section className="panel" aria-label="Extracted order review">
          <ReviewPanel
            order={order}
            extracting={extracting}
            stage={stage}
            onFieldChange={editField}
            onFieldRevert={revertField}
            onFieldConfirm={confirmField}
            onFieldActivate={setActiveFieldPath}
            hasBlockingRedFields={hasBlockingRedFields}
            blockingFields={blockingFields}
            pushing={pushing}
            pushed={pushed}
            pushResult={pushResult}
            pushError={pushError}
            pushFieldErrors={pushFieldErrors}
            onPush={push}
            onStartOver={startOver}
          />
        </section>
      </main>

      {toastVisible && pushResult && <Toast result={pushResult} onDismiss={dismissToast} />}
    </div>
  );
}

export default App;
