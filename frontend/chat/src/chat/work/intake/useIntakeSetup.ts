import { useEffect, useMemo, useState } from "react";

import type { FieldErrors } from "../../../features/work/intake/WorkIntakeRestSteps";
import { REST_SOURCE, emptyRestForm } from "../../../features/work/intake/restIntakeForm";
import { restStepRefusal } from "../../../features/work/intake/restIntakeModel";
import { refusalOf, stepOfField } from "../../../features/work/intake/restIntakeRefusals";
import { editableDraft, intakeRules, newDraft, stepProblem, withDiscovery } from "../../../features/work/intake/workIntakeDraft";
import type { IntakeDiscovery, IntakeDraft } from "../../../features/work/intake/workIntakeDraft";
import {
  countIntakeMatches, enableIntake, loadIntakeDraft, loadIntakeFields, previewIntake, saveIntakeDraft,
} from "../../../features/work/intake/workIntakeSetupApi";
import type { IntakeSource } from "../../../features/work/intake/workIntakeTypes";
import { failure, message, type Message } from "../flows/flowText";
import { problemText } from "./intakeText";

export type IntakeSetupTarget = { sourceKind: string } | { intakeId: string };
export type PreviewResult = { summary: Record<string, unknown>; items: Array<Record<string, unknown>> };

const REQUEST_FAILED = message("The request failed.", "Die Anfrage ist fehlgeschlagen.");
const refusalWords = (error: unknown) => failure(error as Error, REQUEST_FAILED);
const sentence = (words: string): Message => message(words, problemText(words, "de"));

function readPreview(result: Record<string, unknown>): PreviewResult {
  const run = (result.sync_run ?? {}) as { summary?: Record<string, unknown> };
  const summary = (result.summary as Record<string, unknown> | undefined) ?? run.summary ?? {};
  return { summary, items: Array.isArray(result.items) ? (result.items as Array<Record<string, unknown>>) : [] };
}

// The drawer's state: the connections that can feed work, the draft (null while an existing intake loads), whether it
// holds changes no save has stored, and the current step with what it found, counted and previewed.
export function useIntakeSetupState(sources: IntakeSource[], target: IntakeSetupTarget) {
  const connections = useMemo(() => sources.filter((source) => source.work_capable).flatMap((source) =>
    source.connections.map((connection) => ({
      ...connection, kind: source.kind, label: source.label, inKnowledge: source.knowledge !== null, hasIntake: source.work_state === "set_up",
    }))), [sources]);
  const [draft, setDraft] = useState<IntakeDraft | null>(() => {
    if ("intakeId" in target) return null;
    const first = connections.find((entry) => !target.sourceKind || entry.kind === target.sourceKind);
    return newDraft(first?.kind ?? target.sourceKind, first?.id ?? "");
  });
  const [unsaved, setUnsaved] = useState(false);
  const [step, setStep] = useState(0);
  const [found, setFound] = useState<IntakeDiscovery | null>(null);
  const [count, setCount] = useState<number | null>(null);
  const [preview, setPreview] = useState<PreviewResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Message | null>(null);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  return { connections, draft, setDraft, unsaved, setUnsaved, step, setStep, found, setFound, count, setCount, preview, setPreview,
    busy, setBusy, error, setError, fieldErrors, setFieldErrors };
}

export type SetupState = ReturnType<typeof useIntakeSetupState>;
export type SetupConnection = SetupState["connections"][number];

// The existing intake's draft, the chosen connection's fields, and the match count while What is edited.
export function useIntakeLoads(workspaceId: string, target: IntakeSetupTarget, state: SetupState) {
  const { draft, setDraft, step, setFound, setCount, setError } = state;
  useEffect(() => {
    if (!("intakeId" in target)) return;
    loadIntakeDraft(workspaceId, target.intakeId).then((loaded) => setDraft(editableDraft(loaded))).catch((error) => setError(refusalWords(error)));
  }, [workspaceId, target, setDraft, setError]);

  const sourceKey = draft ? `${draft.source_type}:${draft.connection_id}` : "";
  useEffect(() => {
    if (!draft?.connection_id) return;
    let active = true;
    setFound(null);
    loadIntakeFields(workspaceId, draft.source_type, draft.connection_id)
      .then((next) => { if (active) { setFound(next); setDraft((current) => (current ? withDiscovery(current, next) : current)); } })
      .catch((error) => active && setError(refusalWords(error)));
    return () => { active = false; };
    // Discovery follows the chosen connection only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workspaceId, sourceKey]);

  const whatKey = draft ? JSON.stringify(draft.what) : "";
  useEffect(() => {
    if (!draft || step !== 1 || !intakeRules(draft.source_type)?.canCount?.(draft.what)) {
      setCount(null);
      return;
    }
    let active = true;
    const timer = setTimeout(() => {
      countIntakeMatches(workspaceId, draft).then((result) => active && setCount(result.count ?? null)).catch(() => active && setCount(null));
    }, 400);
    return () => { active = false; clearTimeout(timer); };
    // The count follows the selection only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workspaceId, step, sourceKey, whatKey]);
}

// Runs a request of the drawer as busy and shows its refusal in words; a Custom REST refusal at a field is shown at that
// field, on the step that edits it.
function guardedRequest(rest: boolean, { setStep, setBusy, setError, setFieldErrors }: SetupState) {
  function refused(error: unknown) {
    const refusal = refusalOf(error);
    // The Sync is the one field every source shares; its refusal (422) is shown at the select.
    if (!rest && refusal.field !== "how.sync_mode") { setError(refusalWords(error)); return; }
    const at = stepOfField(refusal.field);
    if (refusal.field) setFieldErrors({ [refusal.field]: refusal.text });
    if (at !== null && at !== 4) setStep(at);
    setError(refusal.field && at !== null ? null : sentence(refusal.text));
  }

  return async function guarded(work: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (error) {
      refused(error);
    } finally {
      setBusy(false);
    }
  };
}

// The drawer's steps: update a field, save and preview, enable, and move on when the step is complete.
export function intakeActions(draft: IntakeDraft, state: SetupState, workspaceId: string, onDone: (done: Message) => void) {
  const { step, setStep, found, setDraft, setUnsaved, setError, setFieldErrors, setPreview } = state;
  const update = (patch: Partial<IntakeDraft>) => {
    setDraft({ ...draft, ...patch }); setUnsaved(true); setError(null); setFieldErrors({}); setPreview(null);
  };
  const problem = stepProblem(step, draft, found);
  const rest = draft.source_type === REST_SOURCE;
  const guarded = guardedRequest(rest, state);

  const runPreview = () => guarded(async () => {
    const saved = editableDraft(await saveIntakeDraft(workspaceId, draft));
    setDraft(saved);
    setUnsaved(false);
    setStep(4);
    setPreview(readPreview(await previewIntake(workspaceId, saved.id as string)));
  });

  async function finish() {
    if (!draft.id) return;
    if (draft.is_active) { onDone(message("Intake saved.", "Eingang gespeichert.")); return; }
    const id = draft.id;
    await guarded(async () => {
      const result = await enableIntake(workspaceId, id);
      onDone(result.first_run_error
        ? message("Intake enabled. The first run failed; see its run history.", "Eingang aktiviert. Der erste Lauf ist fehlgeschlagen; siehe Laufverlauf.")
        : message("Intake enabled. The first run started.", "Eingang aktiviert. Der erste Lauf wurde gestartet."));
    });
  }

  function next() {
    if (problem) {
      // A Custom REST problem is shown at its field; the other sources show it below the step.
      const refusal = rest ? restStepRefusal(step, draft.rest ?? emptyRestForm(), found?.list_operations?.find((entry) => entry.op_key === draft.rest?.operation)) : null;
      if (refusal) setFieldErrors({ [refusal.field]: refusal.text }); else setError(sentence(problem));
      return;
    }
    if (step < 3) setStep(step + 1);
    else if (step === 3) void runPreview();
    else void finish();
  }
  return { update, next };
}
