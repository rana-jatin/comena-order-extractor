import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlreadyPushedError,
  ApiError,
  buildPushPayload,
  extractOrder,
  pushToErp,
} from "../api/client";
import type { ApiErrorDetail, ErpPushResponse, ExtractedOrder } from "../api/types";
import { getEffectiveTier } from "../utils/confidence";
import {
  collectConfirmedPaths,
  confirmFieldByPath,
  iterateFields,
  revertFieldByPath,
  setFieldByPath,
  type FieldPath,
} from "../utils/fieldPaths";

/** The pipeline stage the UI believes it is in.
 *
 * The backend runs two sequential LLM calls and then a batch of deterministic
 * checks, but it answers in a single response, so these transitions are driven
 * on a timer rather than streamed. They exist because the alternative — a
 * frozen panel and a button that says "Extracting..." — hides both the wait and
 * the architecture doing the work. Once the response lands, the real per-stage
 * timings from `stage_metrics` replace the estimate.
 */
export type ExtractionStage = "draft" | "validation" | "checks";

const STAGE_TIMINGS: Array<{ stage: ExtractionStage; afterMs: number }> = [
  { stage: "validation", afterMs: 1400 },
  { stage: "checks", afterMs: 6000 },
];

export function useExtraction() {
  const [emailText, setEmailText] = useState("");
  const [order, setOrder] = useState<ExtractedOrder | null>(null);
  const [extracting, setExtracting] = useState(false);
  const [stage, setStage] = useState<ExtractionStage>("draft");
  const [extractError, setExtractError] = useState<ApiError | null>(null);
  const [editingEmail, setEditingEmail] = useState(true);

  const [activeFieldPath, setActiveFieldPath] = useState<FieldPath | null>(null);

  const [pushing, setPushing] = useState(false);
  const [pushResult, setPushResult] = useState<ErpPushResponse | null>(null);
  const [pushError, setPushError] = useState<ApiError | null>(null);
  const [toastVisible, setToastVisible] = useState(false);

  const abortRef = useRef<AbortController | null>(null);
  const stageTimers = useRef<number[]>([]);

  const clearStageTimers = useCallback(() => {
    stageTimers.current.forEach(window.clearTimeout);
    stageTimers.current = [];
  }, []);

  useEffect(() => {
    return () => {
      clearStageTimers();
      abortRef.current?.abort();
    };
  }, [clearStageTimers]);

  const extract = useCallback(async () => {
    if (!emailText.trim()) return;

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setExtracting(true);
    setStage("draft");
    setExtractError(null);
    setPushResult(null);
    setPushError(null);
    setToastVisible(false);
    setActiveFieldPath(null);

    clearStageTimers();
    stageTimers.current = STAGE_TIMINGS.map(({ stage: next, afterMs }) =>
      window.setTimeout(() => setStage(next), afterMs),
    );

    try {
      const result = await extractOrder(emailText, { signal: controller.signal });
      setOrder(result);
      setEditingEmail(false);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      setExtractError(err instanceof ApiError ? err : new ApiError(0, {}));
      setOrder(null);
    } finally {
      clearStageTimers();
      if (abortRef.current === controller) setExtracting(false);
    }
  }, [emailText, clearStageTimers]);

  const changeEmailText = useCallback((text: string) => {
    setEmailText(text);
    setEditingEmail(true);
  }, []);

  const editField = useCallback((path: FieldPath, value: string) => {
    setOrder((current) => (current ? setFieldByPath(current, path, value) : current));
    // A fresh edit invalidates any prior push attempt's error state.
    setPushError(null);
  }, []);

  const revertField = useCallback((path: FieldPath) => {
    setOrder((current) => (current ? revertFieldByPath(current, path) : current));
    setPushError(null);
  }, []);

  const confirmField = useCallback((path: FieldPath, confirmed: boolean) => {
    setOrder((current) => (current ? confirmFieldByPath(current, path, confirmed) : current));
    setPushError(null);
  }, []);

  const blockingFields = useMemo(
    () =>
      order
        ? iterateFields(order)
            .filter(({ field }) => getEffectiveTier(field) === "red")
            .map(({ path }) => path)
        : [],
    [order],
  );

  const hasBlockingRedFields = order === null || blockingFields.length > 0;
  const pushed = pushResult !== null;

  const push = useCallback(async () => {
    if (!order || hasBlockingRedFields || pushed) return;

    setPushing(true);
    setPushError(null);
    try {
      const result = await pushToErp(buildPushPayload(order, collectConfirmedPaths(order)));
      setPushResult(result);
      setToastVisible(true);
    } catch (err) {
      if (err instanceof AlreadyPushedError) {
        // Not a failure: the order exists, so show it rather than inviting a
        // second attempt that would create a duplicate.
        setPushResult({
          erp_order_id: err.existing.erp_order_id,
          pushed_at: err.existing.pushed_at,
          edited_fields: [],
          confirmed_fields: [],
        });
        setToastVisible(true);
      } else {
        setPushError(err instanceof ApiError ? err : new ApiError(0, {}));
      }
    } finally {
      setPushing(false);
    }
  }, [order, hasBlockingRedFields, pushed]);

  const startOver = useCallback(() => {
    setOrder(null);
    setPushResult(null);
    setPushError(null);
    setExtractError(null);
    setToastVisible(false);
    setActiveFieldPath(null);
    setEditingEmail(true);
  }, []);

  const pushFieldErrors: ApiErrorDetail[] = pushError?.fieldErrors ?? [];

  return {
    // email
    emailText,
    setEmailText: changeEmailText,
    editingEmail,
    setEditingEmail,

    // extraction
    order,
    extracting,
    stage,
    extractError,
    extract,

    // review
    editField,
    revertField,
    confirmField,
    activeFieldPath,
    setActiveFieldPath,
    blockingFields,
    hasBlockingRedFields,

    // push
    pushing,
    pushed,
    pushResult,
    pushError,
    pushFieldErrors,
    push,
    toastVisible,
    dismissToast: useCallback(() => setToastVisible(false), []),
    startOver,
  };
}
