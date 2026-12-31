import { useEffect, useRef, useState } from "react";

import type { ProjectOption } from "../../chatOptionTypes";
import { text, useLocale, type Locale } from "../../i18n/index";
import { setWorkflowActive, updateWorkflow } from "./workflowLifecycleApi";
import { isStaleRefusal, mappingSummary, switchedPolicy, workflowGroups, workflowMode } from "./workflowLifecycleModel";
import type { Confirmation } from "./workflowLifecycleModel";
import type { WorkWorkflowDefinition } from "../../features/work/workSyncWorkflowTypes";
import { neutralLabel } from "../../features/work/syncNames";
import {
  activationConfirmationText, extrasText, mappingColumns, modeConfirmationText, modeText, refusalText,
} from "./WorkWorkflowListText";
import "./workTransition.css";

type Pending = { workflowId: string; kind: "mode" | "activation" };
type Shown = { workflowId: string; ok: boolean; words: (locale: Locale) => string };

/** Saves the confirmed change and returns the sentence that says what the workflow is now. */
async function saveChange(workflow: WorkWorkflowDefinition, kind: Pending["kind"]): Promise<Shown["words"]> {
  if (kind === "mode") {
    const saved = await updateWorkflow(workflow.id, { sync_policy: switchedPolicy(workflow) }, workflow.updated_at);
    const name = saved.name || workflow.name;
    const mode = workflowMode(saved);
    return (to) => text(to, `“${name}” now: ${modeText(mode, to)}.`, `„${name}“ jetzt: ${modeText(mode, to)}.`);
  }
  const saved = await setWorkflowActive(workflow.id, !workflow.is_active, workflow.updated_at);
  const name = saved.name || workflow.name;
  return (to) => text(to, `“${name}” is now ${saved.is_active ? "active" : "inactive"}.`,
    `„${name}“ ist jetzt ${saved.is_active ? "aktiv" : "inaktiv"}.`);
}

// The open question, the running save and the last message of the list.
function useWorkflowChange(onChanged: () => Promise<void> | void) {
  const [pending, setPending] = useState<Pending | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<Shown | null>(null);

  const ask = (workflowId: string, kind: Pending["kind"]) => { setMessage(null); setPending({ workflowId, kind }); };
  const confirm = async (workflow: WorkWorkflowDefinition, kind: Pending["kind"]) => {
    const show = (ok: boolean, words: Shown["words"]) => setMessage({ workflowId: workflow.id, ok, words });
    setBusy(true);
    setMessage(null);
    try {
      show(true, await saveChange(workflow, kind));
      setPending(null);
      await onChanged();
    } catch (error) {
      show(false, (to) => refusalText(error, to));
      // A newer version was saved elsewhere: reload it and close this confirmation, which describes the old one.
      if (isStaleRefusal(error)) {
        setPending(null);
        await Promise.resolve(onChanged()).catch(() => undefined);
      }
    } finally {
      setBusy(false);
    }
  };

  return { pending, busy, message, ask, cancel: () => setPending(null), confirm };
}

// The workflows per Workspace: name, mode (a warning badge when it writes to the source), active state and, on demand,
// what each mapped state writes. Activation and the mode switch each ask first and list exactly what changes.
export function WorkWorkflowList({ workflows, projects = [], onChanged }: {
  workflows: WorkWorkflowDefinition[];
  projects?: ProjectOption[];
  onChanged: () => Promise<void> | void;
}) {
  const locale = useLocale();
  const { pending, busy, message, ask, cancel, confirm } = useWorkflowChange(onChanged);

  if (!workflows.length) return null;
  return (
    <div className="work-transition__block" data-testid="workflow-list">
      {workflowGroups(workflows, projects).map((group) => {
        const title = group.key ? group.title : text(locale, group.title, "Alle Workspaces");
        return (
          <section key={group.key || "global"} aria-label={text(locale, `Workflows of ${title}`, `Workflows von ${title}`)} className="work-transition__block">
            <div className="work-area__eyebrow">{title}</div>
            {group.workflows.map((workflow) => (
              <WorkflowCard key={workflow.id} workflow={workflow} busy={busy}
                open={pending?.workflowId === workflow.id ? pending.kind : null}
                shown={message?.workflowId === workflow.id ? message : null}
                onAsk={(kind) => ask(workflow.id, kind)}
                onCancel={cancel} onConfirm={(kind) => void confirm(workflow, kind)} />
            ))}
          </section>
        );
      })}
    </div>
  );
}

function WorkflowCard({ workflow, busy, open, shown, onAsk, onCancel, onConfirm }: {
  workflow: WorkWorkflowDefinition; busy: boolean; open: Pending["kind"] | null; shown: Shown | null;
  onAsk: (kind: Pending["kind"]) => void; onCancel: () => void; onConfirm: (kind: Pending["kind"]) => void;
}) {
  const locale = useLocale();
  const mode = workflowMode(workflow);
  const askMode = useRef<HTMLButtonElement>(null);
  const askActive = useRef<HTMLButtonElement>(null);
  const confirmation = open === "mode" ? modeConfirmationText(workflow, locale) : open ? activationConfirmationText(workflow, locale) : null;
  const cancel = () => {
    (open === "mode" ? askMode : askActive).current?.focus();
    onCancel();
  };
  return (
    <article className="work-dry-run" data-testid="workflow-card" data-workflow={workflow.id}>
      <div className="work-card__topline">
        <strong>{workflow.name}</strong>
        <span>
          <span className="work-transition__caption">{text(locale, neutralLabel("sync_mode"), "Synchronisierungsmodus")}</span>{" "}
          <span className={`work-badge work-badge--${mode === "execute" ? "attention" : "neutral"}`} data-testid="workflow-mode">
            {modeText(mode, locale)}
          </span>{" "}
          <span className={`work-badge work-badge--${workflow.is_active ? "active" : "neutral"}`} data-testid="workflow-active">
            {workflow.is_active ? text(locale, "active", "aktiv") : text(locale, "inactive", "inaktiv")}
          </span>
          {workflow.is_default ? <> <span className="work-badge work-badge--neutral">{text(locale, "default", "Standard")}</span></> : null}
        </span>
      </div>
      {mode === "execute" ? (
        <p className="work-area__notice" role="note" data-testid="workflow-execute-warning">
          {text(locale, "Applying a transition with this workflow writes to the source for every state that writes back.",
            "Das Anwenden eines Übergangs mit diesem Workflow schreibt für jeden Status, der zurückschreibt, in die Quelle.")}
        </p>
      ) : null}
      <MappingTable workflow={workflow} locale={locale} />
      <div className="work-sync-card__actions">
        <button ref={askMode} type="button" className="work-area__button" disabled={busy} onClick={() => onAsk("mode")}>
          {mode === "execute" ? text(locale, "Switch to dry-run only…", "Auf Probelauf umstellen…") : text(locale, "Switch to execute…", "Auf Schreiben umstellen…")}
        </button>
        <button ref={askActive} type="button" className="work-area__button" disabled={busy} onClick={() => onAsk("activation")}>
          {workflow.is_active ? text(locale, "Deactivate…", "Deaktivieren…") : text(locale, "Activate…", "Aktivieren…")}
        </button>
      </div>
      {confirmation && open ? (
        <ConfirmBox key={open} confirmation={confirmation} busy={busy} locale={locale} onConfirm={() => onConfirm(open)} onCancel={cancel} />
      ) : null}
      {shown ? (
        <p className={shown.ok ? "work-area__notice" : "work-area__error"} role={shown.ok ? "status" : "alert"} data-testid="workflow-message">
          {shown.words(locale)}
        </p>
      ) : null}
    </article>
  );
}

function MappingTable({ workflow, locale }: { workflow: WorkWorkflowDefinition; locale: Locale }) {
  const rows = mappingSummary(workflow);
  const columns = mappingColumns(locale);
  if (!rows.length) {
    return <p className="admin-panel__hint">{text(locale, "No state is mapped to a status in the source.", "Kein Status ist einem Status in der Quelle zugeordnet.")}</p>;
  }
  return (
    <details className="work-flows__more">
      <summary>{text(locale, `What each state writes (${rows.length})`, `Was jeder Status schreibt (${rows.length})`)}</summary>
      <table className="admin-panel__table work-cards" data-testid="workflow-mappings">
        <thead><tr>{columns.map((column) => <th key={column}>{column}</th>)}</tr></thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.state}>
              {[row.label, row.status || "–", row.transition || "–", extrasText(workflow, row, locale) || "–",
                row.syncBack ? text(locale, "yes", "ja") : text(locale, "no", "nein")]
                .map((cell, index) => <td key={columns[index]} data-label={columns[index]}>{cell}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

function ConfirmBox({ confirmation, busy, locale, onConfirm, onCancel }: {
  confirmation: Confirmation; busy: boolean; locale: Locale; onConfirm: () => void; onCancel: () => void;
}) {
  const safe = useRef<HTMLButtonElement>(null);
  useEffect(() => { safe.current?.focus(); }, []);
  return (
    <div className="work-transition__block work-flows__confirm" role="group" aria-label={confirmation.title} data-testid="workflow-confirmation"
      onKeyDown={(event) => { if (event.key === "Escape" && !busy) { event.stopPropagation(); onCancel(); } }}>
      <p className="work-transition__heading">{confirmation.title}</p>
      <ul className="work-detail__object-list">
        {confirmation.lines.map((line) => <li key={line}>{line}</li>)}
      </ul>
      <div className="work-flows__actions">
        <button type="button" className={`work-area__button${confirmation.danger ? " work-area__button--danger" : " work-area__button--primary"}`}
          disabled={busy} onClick={onConfirm}>
          {busy ? text(locale, "Saving…", "Wird gespeichert…") : confirmation.confirmLabel}
        </button>
        <button ref={safe} type="button" className="work-area__button" disabled={busy} onClick={onCancel}>{text(locale, "Cancel", "Abbrechen")}</button>
      </div>
    </div>
  );
}
