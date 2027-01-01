import { useRef, useState, type ReactNode } from "react";

import { text, useLocale, type Locale } from "../../i18n/index";
import { applyWorkTransition, previewWorkTransition } from "./workTransitionApi";
import "./workTransition.css";
import {
  previewBinding,
  preselectedWorkflow,
  targetStates,
  workflowsForItem,
  workflowsHref,
} from "./workTransitionModel";
import { TransitionConfirmation, TransitionRefusal, type Busy } from "./WorkItemTransitionConfirmation";
import { invalidPreviewText, transitionPlanIn, transitionRefusalIn, transitionResultIn, type RefusalView } from "./WorkItemTransitionText";
import type { WorkItem } from "./workItemTypes";
import type { WorkTransitionPreview, WorkWorkflowDefinition } from "../../features/work/workSyncWorkflowTypes";

// Refusal and result are kept as facts, so their words follow a language change.
type Refusal = { invalid: string | null } | { error: unknown } | null;
type Result = { state: string; preview: WorkTransitionPreview | null | undefined } | null;

type TransitionContext = {
  item: WorkItem;
  workflow: WorkWorkflowDefinition | null;
  reason: string;
  guard: string | null;
  setBusy: (busy: Busy) => void;
  setPreview: (preview: WorkTransitionPreview | null) => void;
  setRefusal: (refusal: Refusal) => void;
};

// `begin` clears the form's last answer and returns whether this preview is still the one asked for: an answer for
// choices changed meanwhile is dropped.
async function runTransitionPreview(ctx: TransitionContext, toState: string, begin: () => () => boolean) {
  const { item, workflow, reason, guard, setBusy, setPreview, setRefusal } = ctx;
  if (!workflow || !toState) return;
  const isCurrent = begin();
  setBusy("preview");
  try {
    const response = await previewWorkTransition({
      workflowId: workflow.id, workItemId: item.id, toState, reason, sourceUpdatedAt: guard,
    });
    if (!isCurrent()) return;
    if (response.preview.valid === false) setRefusal({ invalid: response.preview.error || null });
    else setPreview(response.preview);
  } catch (error) {
    if (isCurrent()) setRefusal({ error });
  } finally {
    if (isCurrent()) setBusy(null);
  }
}

async function applyTransition(
  ctx: TransitionContext & { setResult: (result: Result) => void; setToState: (state: string) => void },
  preview: WorkTransitionPreview | null,
  onApplied?: () => void,
) {
  const { item, workflow, reason, guard, setBusy, setPreview, setRefusal, setResult, setToState } = ctx;
  if (!workflow || !preview) return;
  setBusy("apply");
  setRefusal(null);
  try {
    const applied = await applyWorkTransition({
      workflowId: workflow.id, workItemId: item.id, toState: preview.to_state, reason, sourceUpdatedAt: guard,
      binding: previewBinding(preview),
    });
    setResult({ state: applied.work_state || preview.to_state, preview: applied.preview });
    setPreview(null);
    setToState("");
    onApplied?.();
  } catch (error) {
    // A refused apply never leaves its preview to be applied again: the author previews anew.
    setPreview(null);
    setRefusal({ error });
  } finally {
    setBusy(null);
  }
}

type FormProps = {
  locale: Locale;
  candidates: WorkWorkflowDefinition[];
  workflowId: string;
  states: ReturnType<typeof targetStates>;
  toState: string;
  reason: string;
  busy: Busy;
  setWorkflowId: (workflowId: string) => void;
  setToState: (state: string) => void;
  setReason: (reason: string) => void;
  reset: () => void;
  runPreview: () => Promise<void>;
  children: ReactNode;
};

function TransitionForm(props: FormProps) {
  const { locale, candidates, workflowId, states, toState, reason, busy, setWorkflowId, setToState, setReason, reset, runPreview } = props;
  return (
    <div className="work-dry-run" data-testid="work-item-transition">
      {candidates.length > 1 ? (
        <label>
          Workflow
          <select value={workflowId} onChange={(event) => { setWorkflowId(event.target.value); setToState(""); reset(); }}>
            {candidates.map((entry) => <option key={entry.id} value={entry.id}>{entry.name}</option>)}
          </select>
        </label>
      ) : null}
      <label>
        {text(locale, "Move to", "Verschieben nach")}
        <select value={toState} aria-label={text(locale, "Target state", "Zielstatus")}
          onChange={(event) => { setToState(event.target.value); reset(); }}>
          <option value="">{text(locale, "Choose a state…", "Status wählen…")}</option>
          {states.map((state) => <option key={state.key} value={state.key}>{state.label || state.key}</option>)}
        </select>
      </label>
      <label>
        {text(locale, "Reason (optional, recorded with the transition)", "Grund (optional, wird mit dem Übergang gespeichert)")}
        <input value={reason} aria-label={text(locale, "Transition reason", "Grund des Übergangs")}
          onChange={(event) => { setReason(event.target.value); reset(); }} />
      </label>
      <div>
        <button type="button" className="work-area__button" disabled={!toState || busy !== null} onClick={() => void runPreview()}>
          {busy === "preview" ? text(locale, "Previewing…", "Vorschau wird erstellt…") : text(locale, "Preview", "Vorschau")}
        </button>
      </div>
      {props.children}
    </div>
  );
}

function refusalView(locale: Locale, refusal: NonNullable<Refusal>, sourceType: WorkItem["source_type"]): RefusalView {
  if ("error" in refusal) return transitionRefusalIn(locale, refusal.error, sourceType);
  return { text: refusal.invalid ?? invalidPreviewText(locale), offers: null };
}

function NoWorkflow({ locale, projectId }: { locale: Locale; projectId: WorkItem["project_id"] }) {
  return (
    <p className="work-detail__empty" data-testid="transition-no-workflow">
      {text(locale, "No active workflow covers this item yet, so it cannot be moved here.",
        "Noch kein aktiver Workflow deckt diesen Vorgang ab, daher kann er hier nicht verschoben werden.")}{" "}
      <a href={workflowsHref(projectId)}>
        {text(locale, "Publish a workflow for it in Agents › Workflows", "Unter Agents › Workflows einen Workflow dafür veröffentlichen")}
      </a>{text(locale, ", then move it here.", ", danach hier verschieben.")}
    </p>
  );
}

// The form (workflow, target state, reason, Preview), then the confirmation, the refusal and the result.
export function WorkItemTransition({
  item,
  workflows,
  onApplied,
}: {
  item: WorkItem;
  workflows: WorkWorkflowDefinition[];
  onApplied?: () => void;
}) {
  const locale = useLocale();
  const candidates = workflowsForItem(item, workflows);
  const [workflowId, setWorkflowId] = useState(() => preselectedWorkflow(item, candidates)?.id ?? "");
  const workflow = candidates.find((entry) => entry.id === workflowId) ?? null;
  const [toState, setToState] = useState("");
  const [reason, setReason] = useState("");
  const [preview, setPreview] = useState<WorkTransitionPreview | null>(null);
  const [busy, setBusy] = useState<Busy>(null);
  const [refusal, setRefusal] = useState<Refusal>(null);
  const guard = item.last_source_updated_at ?? null;
  const [result, setResult] = useState<Result>(null);
  const previewTicket = useRef(0);

  if (!candidates.length) {
    return <NoWorkflow locale={locale} projectId={item.project_id} />;
  }
  // Any change discards the preview, also one still on its way: the apply is always the transition the author confirmed.
  const reset = () => {
    previewTicket.current += 1;
    setBusy((current) => (current === "preview" ? null : current));
    setPreview(null);
    setRefusal(null);
    setResult(null);
  };
  const beginPreview = () => {
    reset();
    const ticket = previewTicket.current;
    return () => ticket === previewTicket.current;
  };
  const label = (key: string) => workflow?.states.find((state) => state.key === key)?.label || key;
  const ctx = { item, workflow, reason, guard, setBusy, setPreview, setRefusal };

  return (
    <TransitionForm locale={locale} candidates={candidates} workflowId={workflowId} states={targetStates(item, workflow)}
      toState={toState} reason={reason} busy={busy} setWorkflowId={setWorkflowId} setToState={setToState} setReason={setReason}
      reset={reset} runPreview={() => runTransitionPreview(ctx, toState, beginPreview)}>
      {preview ? (
        <TransitionConfirmation item={item} preview={preview} plan={transitionPlanIn(locale, item, workflow, preview)} label={label}
          busy={busy} apply={() => applyTransition({ ...ctx, setResult, setToState }, preview, onApplied)} reset={reset} locale={locale} />
      ) : null}
      {refusal ? (
        <TransitionRefusal refusal={refusalView(locale, refusal, item.source_type)} sourceType={item.source_type} locale={locale} />
      ) : null}
      {result ? (
        <p className="work-area__notice" role="status" data-testid="transition-result">
          {transitionResultIn(locale, label(result.state), result.preview, item.source_type)}
        </p>
      ) : null}
    </TransitionForm>
  );
}
