import { useEffect, useRef, useState } from "react";

import "./workItemsLean.css";
import { text, useLocale, type Locale } from "../../i18n/index";
import { readJson } from "../../features/api/chatApiClient";
import { chatSessionHref } from "../../features/workflowRun/workflowRunModel";
import { startRunBody, startableWorkflowsPath, WORKFLOW_RUNS_PATH } from "../../features/workflowRun/workflowRunRequests";
import { type StartableWorkflow } from "../../features/workflowRun/workflowRunTypes";
import { readRuntimeTargetChoices, runtimeTargetsPath, type RuntimeTargetChoices } from "../../features/workflowRun/runtimeTargetModel";
import { RunOnSelect } from "../workflowRun/RunOnSelect";
import { RunModelSelect } from "../workflowRun/RunModelSelect";
import { targetWithModel } from "../../features/workflowRun/runModelModel";
import { INSTALL_LAUNCHER_HREF } from "../../features/workflowRun/workflowRunModel";
import { useEffectiveEngine } from "../engines/useEffectiveEngine";
import { WorkItemLimitsFields } from "./WorkItemLimitsFields";
import { WorkItemRunConfirm } from "./WorkItemRunConfirm";
import { advancedField, modelRefusal, runBlockedReason, targetHelpText, type FieldText } from "./WorkItemRunText";
import { workflowsHref } from "./workTransitionModel";
import { advancedOpen, chosenTarget } from "./workItemRunStartModel";
import type { WorkItem } from "./workItemTypes";

// The refusal of a workflow that builds or tests on the server (backend foreign_build_guard.SERVER_BUILD_NOT_ALLOWED).
const SERVER_BUILD_NOT_ALLOWED = "server_build_not_allowed";

function useRunStartState(item: WorkItem, focusOnOpen: boolean) {
  const workflowField = useRef<HTMLSelectElement | null>(null);
  const [startable, setStartable] = useState<StartableWorkflow[] | null>(null);
  const [workflowKey, setWorkflowKey] = useState("");
  const [repository, setRepository] = useState("");
  const [branch, setBranch] = useState("");
  const [targets, setTargets] = useState<RuntimeTargetChoices>({ options: [], default: "server" });
  const [targetKey, setTargetKey] = useState("");
  // The refusal itself, so its words follow a language change.
  const [failure, setFailure] = useState<{ error: unknown } | null>(null);
  const [busy, setBusy] = useState(false);
  const [limitsSet, setLimitsSet] = useState(false);
  const engine = useEffectiveEngine(item.project_id);
  const [model, setModel] = useState("");
  // The choices the open confirmation names; any other choice closes it.
  const [confirming, setConfirming] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    void readJson<{ workflows: StartableWorkflow[]; entry_workflow?: string | null }>(
      startableWorkflowsPath(item.project_id, item.id))
      .then((payload) => {
        if (cancelled) return;
        setStartable(payload.workflows);
        // The item's entry workflow (triage, or the incident analysis for an incident) is preselected, never started.
        if (payload.entry_workflow) setWorkflowKey((chosen) => chosen || (payload.entry_workflow ?? ""));
      })
      .catch(() => !cancelled && setStartable([]));
    // Where the run executes: the user's devices and folders, the default their last choice here.
    void readJson<unknown>(runtimeTargetsPath(item.project_id))
      .then((payload) => !cancelled && setTargets(readRuntimeTargetChoices(payload)))
      .catch(() => !cancelled && setTargets({ options: [], default: "server" }));
    return () => {
      cancelled = true;
    };
  }, [item.id, item.project_id]);

  const listed = Boolean(startable?.length);
  useEffect(() => {
    if (!focusOnOpen || !listed) return;
    workflowField.current?.focus({ preventScroll: true });
    workflowField.current?.scrollIntoView?.({ block: "nearest" });
  }, [focusOnOpen, listed]);
  return { workflowField, startable, workflowKey, setWorkflowKey, repository, setRepository, branch, setBranch, targets, targetKey,
    setTargetKey, failure, setFailure, busy, setBusy, limitsSet, setLimitsSet, engine, model, setModel, confirming, setConfirming };
}

type RunStartState = ReturnType<typeof useRunStartState>;

const choicesOf = (run: RunStartState) =>
  JSON.stringify([run.workflowKey, run.targetKey || run.targets.default, run.model, run.repository, run.branch]);

async function startRun(run: RunStartState, item: WorkItem, target: ReturnType<typeof chosenTarget>) {
  const { workflowKey, repository, branch, model, setBusy, setFailure, setConfirming } = run;
  setBusy(true);
  setFailure(null);
  try {
    const payload = await readJson<{ session_id: string }>(WORKFLOW_RUNS_PATH, {
      method: "POST",
      body: JSON.stringify(startRunBody(workflowKey, item.id, repository, branch,
        targetWithModel(target?.target ?? null, model))),
    });
    window.location.assign(chatSessionHref(payload.session_id));
  } catch (error) {
    setFailure({ error });
  } finally {
    setConfirming(null);
    setBusy(false);
  }
}

function RunStartFields({ run, item, startable, id, target, locale }: {
  run: RunStartState; item: WorkItem; startable: StartableWorkflow[]; id: (name: string) => string;
  target: ReturnType<typeof chosenTarget>; locale: Locale;
}) {
  const { workflowField, workflowKey, setWorkflowKey, targets, targetKey, setTargetKey, engine, model, setModel, failure,
    setFailure, busy, repository, branch, confirming, setConfirming } = run;
  const blockedReason = runBlockedReason(locale, workflowKey, busy, item.project_id);
  const confirmOpen = confirming !== null && confirming === choicesOf(run);
  return (
    <>
      <div className="admin-panel__field">
        <label htmlFor={id("start")}>Workflow</label>
        <select id={id("start")} ref={workflowField} className="admin-panel__input" value={workflowKey}
          onChange={(event) => setWorkflowKey(event.target.value)}>
          <option value="">{text(locale, "Choose a workflow", "Workflow wählen")}</option>
          {startable.map((workflow) => (
            <option key={workflow.key} value={workflow.key}>{workflow.title}</option>
          ))}
        </select>
      </div>
      <RunOnSelect id={id("target")} options={targets.options} value={targetKey || targets.default}
        onChange={setTargetKey} help={targetHelpText(locale, target)} />
      <RunModelSelect id={id("model")} projectId={item.project_id ?? ""} engine={engine} target={target?.target ?? null}
        value={model} error={failure ? modelRefusal(locale, failure.error) : null}
        onChange={(next) => { setModel(next); setFailure(null); }} />
      {confirmOpen ? (
        <WorkItemRunConfirm item={item} busy={busy} onCancel={() => setConfirming(null)}
          onConfirm={() => { if (!busy) void startRun(run, item, target); }}
          summary={{ workflow: startable.find((entry) => entry.key === workflowKey)?.title ?? workflowKey,
            location: target?.label ?? "", repository, branch, model }} />
      ) : (
        <div className="work-run-start__actions">
          <button type="button" data-testid="work-run-start-button"
            className={`work-area__button${blockedReason ? "" : " work-area__button--primary"}`}
            disabled={Boolean(blockedReason)} onClick={() => { setFailure(null); setConfirming(choicesOf(run)); }}>
            {text(locale, "Start run", "Lauf starten")}
          </button>
          {blockedReason && !busy ? (
            <span className="work-run-start__hint" data-testid="work-run-start-reason">{blockedReason}</span>
          ) : null}
        </div>
      )}
    </>
  );
}

// Start a workflow run for a Work Item: workflow and run location up front, "Start run" as the one primary action with
// its reason while disabled. It opens a confirmation naming the choices; only that one starts the run.
export function WorkItemRunStart({ item, focusOnOpen = false }: { item: WorkItem; focusOnOpen?: boolean }) {
  const locale = useLocale();
  const run = useRunStartState(item, focusOnOpen);
  const { startable, repository, setRepository, branch, setBranch, targets, targetKey, failure, limitsSet, setLimitsSet } = run;
  const target = chosenTarget(targets, targetKey);

  const id = (name: string) => `run-${name}-${item.id}`;
  return (
    <div className="work-run-start" data-testid="work-run-start">
      {startable && !startable.length ? (
        <p className="work-detail__empty" data-testid="work-run-start-none">
          {text(locale, "No workflow can start for this item yet.", "Für diesen Vorgang kann noch kein Workflow starten.")}{" "}
          <a href={workflowsHref(item.project_id)}>
            {text(locale, "Publish one in Agents › Workflows", "Einen unter Agents › Workflows veröffentlichen")}
          </a>.
        </p>
      ) : null}
      {startable?.length ? (
        <RunStartFields run={run} item={item} startable={startable} id={id} target={target} locale={locale} />
      ) : null}
      <details className="work-run-start__advanced" data-testid="work-run-advanced"
        open={advancedOpen(repository, branch, limitsSet ? "set" : "") || undefined}>
        <summary>{text(locale, "Advanced", "Erweitert")}</summary>
        {startable?.length ? (
          <>
            <AdvancedField id={id("repository")} field={advancedField(locale, "repository")} value={repository} onChange={setRepository} />
            <AdvancedField id={id("branch")} field={advancedField(locale, "branch")} value={branch} onChange={setBranch} />
          </>
        ) : null}
        <WorkItemLimitsFields item={item} onHasValue={setLimitsSet} />
      </details>
      <StartFailure error={failure?.error ?? null} locale={locale} />
    </div>
  );
}

// A refused model shows at its own field; everything else here, with the way to a device when the server may not build.
function StartFailure({ error, locale }: { error: unknown; locale: Locale }) {
  if (!error || modelRefusal(locale, error)) return null;
  const message = error instanceof Error ? error.message : "";
  return (
    <>
      <p className="work-detail__empty" role="alert">
        {message || text(locale, "The run could not start.", "Der Lauf konnte nicht gestartet werden.")}
      </p>
      {(error as { code?: string | null }).code === SERVER_BUILD_NOT_ALLOWED ? (
        <p><a className="admin-panel__action-btn" href={INSTALL_LAUNCHER_HREF} data-testid="run-start-install-launcher">
          {text(locale, "Install octryx-claude", "octryx-claude installieren")}</a></p>
      ) : null}
    </>
  );
}

function AdvancedField({ id, field, value, onChange }: {
  id: string;
  field: FieldText;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <div className="admin-panel__field">
      <label htmlFor={id}>{field.label}</label>
      <input id={id} className="admin-panel__input" value={value} placeholder={field.placeholder}
        type="text" onChange={(event) => onChange(event.target.value)} />
      <p className="work-run-start__hint">{field.hint}</p>
    </div>
  );
}
