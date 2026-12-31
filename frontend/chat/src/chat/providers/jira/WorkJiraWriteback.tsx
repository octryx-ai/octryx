import { useEffect, useRef, useState } from "react";

import { text, useLocale } from "../../../i18n/index";
import type { ProjectOption } from "../../../chatOptionTypes";
import { createWorkWorkflow } from "../../work/workApi";
import type { WorkWorkflowDefinition } from "../../../features/work/workSyncWorkflowTypes";
import { WorkWorkflowList } from "../../work/WorkWorkflowList";
import { DEFAULT_WORKFLOW_PAYLOAD } from "./workWritebackDefaults";

// Work → Configure → Jira write-back: what Work writes back to Jira when an item changes
// state, for the active Workspace (its own write-backs and the ones that apply to every Workspace). Creating one,
// its activation and the execute-mode switch ask for confirmation.
export function WorkJiraWriteback({ workflows, workspaceId, projects, onChanged }: {
  workflows: WorkWorkflowDefinition[];
  workspaceId: string;
  projects: ProjectOption[];
  onChanged: () => Promise<void>;
}) {
  const locale = useLocale();
  const [busy, setBusy] = useState(false);
  // The Workspace the open confirmation names; another Workspace closes it.
  const [confirmingFor, setConfirmingFor] = useState<string | null>(null);
  const [failure, setFailure] = useState<{ message: string } | null>(null);
  const scoped = workflows.filter((workflow) => workflow.project_id === workspaceId || !workflow.project_id);

  async function createStandard() {
    setBusy(true);
    setFailure(null);
    try {
      await createWorkWorkflow({ ...DEFAULT_WORKFLOW_PAYLOAD, project_id: workspaceId, is_default: false });
      setConfirmingFor(null);
      await onChanged();
    } catch (error) {
      setFailure({ message: error instanceof Error ? error.message : "" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="work-intake">
      {scoped.length ? (
        <WorkWorkflowList workflows={scoped} projects={projects} onChanged={onChanged} />
      ) : confirmingFor === workspaceId ? (
        <WritebackConfirm workspace={projects.find((project) => project.id === workspaceId)?.name ?? workspaceId} busy={busy}
          onConfirm={() => void createStandard()} onCancel={() => { setConfirmingFor(null); setFailure(null); }} />
      ) : (
        <div className="admin-panel__empty-state">
          <div>
            <p>
              {text(locale, "No Jira write-back for this Workspace yet. Work items still sync in; nothing is written to Jira.",
                "Für diesen Workspace gibt es noch kein Zurückschreiben nach Jira. Vorgänge werden weiterhin eingelesen; nach Jira wird nichts geschrieben.")}
            </p>
            <button type="button" className="admin-panel__action-btn" disabled={busy} data-testid="writeback-create"
              onClick={() => { setFailure(null); setConfirmingFor(workspaceId); }}>
              {text(locale, "Create the standard write-back (dry-run)", "Standard-Zurückschreiben anlegen (Probelauf)")}
            </button>
          </div>
        </div>
      )}
      {failure ? (
        <div className="work-area__error" role="alert">
          {failure.message || text(locale, "Could not create the write-back.", "Das Zurückschreiben konnte nicht angelegt werden.")}
        </div>
      ) : null}
    </div>
  );
}

const STATE_LABELS = new Map(DEFAULT_WORKFLOW_PAYLOAD.states.map((state) => [state.key, state.label]));

function WritebackConfirm({ workspace, busy, onConfirm, onCancel }: {
  workspace: string; busy: boolean; onConfirm: () => void; onCancel: () => void;
}) {
  const locale = useLocale();
  const group = useRef<HTMLDivElement | null>(null);
  useEffect(() => { group.current?.focus?.(); }, []);
  return (
    <div className="work-detail__confirm" role="group" ref={group} tabIndex={-1} data-testid="writeback-confirm"
      aria-label={text(locale, "Confirm the write-back", "Zurückschreiben bestätigen")}>
      <p className="work-detail__confirm-title">
        {text(locale, `Create the standard write-back for ${workspace}?`, `Standard-Zurückschreiben für ${workspace} anlegen?`)}
      </p>
      <p>
        {text(locale, "It starts in dry-run mode: moves show what would be written, and nothing is written to Jira until someone switches it to execute mode.",
          "Es startet als Probelauf: Beim Verschieben wird angezeigt, was geschrieben würde. Nach Jira wird erst geschrieben, wenn jemand den Ausführungsmodus einschaltet.")}
      </p>
      <details className="work-detail__disclosure">
        <summary>{text(locale, "What it maps", "Was es zuordnet")}</summary>
        <ul className="work-detail__object-list" data-testid="writeback-mappings">
          {Object.entries(DEFAULT_WORKFLOW_PAYLOAD.mappings).map(([key, mapping]) => (
            <li key={key}>{STATE_LABELS.get(key) ?? key} → {mapping.source_status} ({mapping.source_transition})</li>
          ))}
        </ul>
      </details>
      <div className="work-detail__confirm-actions">
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={busy}
          onClick={onConfirm} data-testid="writeback-confirm-create">
          {busy ? text(locale, "Creating…", "Wird angelegt…") : text(locale, "Create in dry-run mode", "Als Probelauf anlegen")}
        </button>
        <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={onCancel} data-testid="writeback-confirm-cancel">
          {text(locale, "Cancel", "Abbrechen")}
        </button>
      </div>
    </div>
  );
}
