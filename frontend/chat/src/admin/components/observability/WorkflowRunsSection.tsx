import { useOpsText, statusText } from "./opsText";
import { useState } from "react";

import type { ReadJsonFn } from "../../hooks/useAdminTabLoader.types";
import { chatSessionHref } from "../../../features/workflowRun/workflowRunModel";
import { RUN_STATUS_FILTERS, runStatusLabel, runStatusTone } from "../../../features/workflowRun/workflowRunStatus";
import { runsListPath, runViewPath } from "../../../features/workflowRun/workflowRunRequests";
import { type RunAction, type RunRow } from "../../../features/workflowRun/workflowRunTypes";
import { Badge, Segmented } from "./obUi";
import { formatTime, readErrorMessage } from "./obFormat";
import { LoadProblem } from "./obList";
import { useOpsView } from "./obView";
import { useObLoad } from "./useObLoad";

const WORKFLOW_RUNS_VIEW = { status: "attention" };

// The approver's place for a run's four-eyes approval: the run names the actions this viewer may take.
function RunApprovalCell({
  runId,
  readJson,
  onDecided,
}: {
  runId: string;
  readJson: ReadJsonFn;
  onDecided: () => void;
}) {
  const t = useOpsText();
  const [actions, setActions] = useState<RunAction[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  const open = async () => {
    if (busy) return;
    setBusy(true);
    setNote(null);
    try {
      const view = await readJson<{ run: { actions: RunAction[] } }>(
        runViewPath(runId),
      );
      const decisions = view.run.actions.filter(
        (action) => action.key === "approve" || action.key === "reject",
      );
      setActions(decisions);
      if (!decisions.length)
        setNote(t("Another admin decides (approval rule: four-eyes).", "Ein anderer Administrator entscheidet nach dem Vier-Augen-Prinzip."));
    } catch (error) {
      setNote(readErrorMessage(error, t("The run could not be loaded.", "Der Lauf konnte nicht geladen werden.")));
    } finally {
      setBusy(false);
    }
  };
  const decide = async (action: RunAction) => {
    if (busy) return;
    setBusy(true);
    setNote(null);
    try {
      await readJson(`${runViewPath(runId)}/actions`, {
        method: "POST",
        body: JSON.stringify({ action: action.key }),
      });
      setActions(null);
      onDecided();
    } catch (error) {
      setNote(readErrorMessage(error, t("The decision could not be recorded.", "Die Entscheidung konnte nicht gespeichert werden.")));
    } finally {
      setBusy(false);
    }
  };

  if (actions === null) {
    return <OpenApproval busy={busy} note={note} onOpen={() => void open()} />;
  }
  return <ApprovalActions busy={busy} actions={actions} note={note} onDecide={(action) => void decide(action)} />;
}

// Before the run was asked which actions this viewer may take.
function OpenApproval({ busy, note, onOpen }: { busy: boolean; note: string | null; onOpen: () => void }) {
  const t = useOpsText();
  return (
    <>
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={onOpen}>
        {t("Decide", "Entscheiden")}
      </button>
      {note ? <span className="ob-warn" role="alert">{note}</span> : null}
    </>
  );
}

// The approve and reject buttons this viewer may use, and why there are none.
function ApprovalActions({
  busy, actions,
  note,
  onDecide,
}: {
  busy: boolean; actions: RunAction[];
  note: string | null;
  onDecide: (action: RunAction) => void;
}) {
  const t = useOpsText();
  return (
    <span className="ob-section__actions">
      {actions.map((action) => (
        <button
          key={action.key}
          type="button"
          className="admin-panel__action-btn"
          disabled={busy} onClick={() => onDecide(action)}
        >
          {t(action.label, action.key === "approve" ? "Genehmigen" : "Ablehnen")}
        </button>
      ))}
      {note ? <span className="ob-muted">{note}</span> : null}
    </span>
  );
}

// Observability → Runs → Workflow runs: runs of workflows anchored on Work
// items, filtered by state; "Needs a decision" lists paused and waiting runs first. Each opens the run's chat,
// where its card decides; nothing is decided here.
export function WorkflowRunsSection({ readJson }: { readJson: ReadJsonFn }) {
  const t = useOpsText();
  const { view: { status }, change } = useOpsView("workflowRuns", WORKFLOW_RUNS_VIEW);
  const { data, current, error, loading, reload } = useObLoad<{ runs: RunRow[] }>(
    readJson, runsListPath(status), t("Workflow runs could not be loaded.", "Workflow-Läufe konnten nicht geladen werden."),
  );
  const rows = current && data ? data.runs : null;

  return (
    <section
      className="ob-section"
      aria-label={t("Workflow runs", "Workflow-Läufe")}
      data-testid="workflow-runs"
    >
      <div className="ob-toolbar">
        <strong>{t("Workflow runs", "Workflow-Läufe")}</strong>
        <Segmented
          label={t("Workflow run state", "Status des Workflow-Laufs")}
          options={RUN_STATUS_FILTERS.map((item) => ({ ...item,
            label: t(item.label, item.value === "attention" ? "Entscheidung nötig" : item.value ? statusText(item.value, item.label) : "Alle"),
          }))}
          value={status}
          onChange={(next) => change({ status: next })}
        />
      </div>
      {error ? <LoadProblem text={error} busy={loading} onRetry={() => void reload()} /> : null}
      {rows && rows.length ? (
        <RunsTable rows={rows} readJson={readJson} onDecided={() => void reload()} />
      ) : rows ? (
        <p className="ob-muted">{t("No workflow run in this state.", "Kein Workflow-Lauf in diesem Status.")}</p>
      ) : loading ? (
        <p className="ob-muted">{t("Loading workflow runs…", "Workflow-Läufe werden geladen…")}</p>
      ) : null}
    </section>
  );
}

// One row per run: its workflow, state, node, ticket and update time, and its decision or chat link.
function RunsTable({
  rows,
  readJson,
  onDecided,
}: {
  rows: RunRow[];
  readJson: ReadJsonFn;
  onDecided: () => void;
}) {
  const t = useOpsText();
  return (
    <table className="admin-panel__table ob-cards">
      <thead>
        <tr>
          <th>Workflow</th>
          <th>{t("State", "Status")}</th>
          <th>{t("Node", "Knoten")}</th>
          <th>Ticket</th>
          <th>{t("Updated", "Aktualisiert")}</th>
          <th />
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.id}>
            <td data-label="Workflow">{row.title}</td>
            <td data-label={t("State", "Status")}>
              <Badge tone={runStatusTone(row.status)}>
                {runStatusLabel(row)}
              </Badge>
            </td>
            <td data-label={t("Node", "Knoten")}>{row.current_node_id ?? ""}</td>
            <td data-label="Ticket">{row.ticket_key ?? ""}</td>
            <td data-label={t("Updated", "Aktualisiert")}>
              {row.updated_at ? formatTime(row.updated_at) : ""}
            </td>
            <td>
              {row.waiting_kind === "awaiting_approval" ? (
                <RunApprovalCell
                  runId={row.id}
                  readJson={readJson}
                  onDecided={onDecided}
                />
              ) : row.session_id ? (
                <a href={chatSessionHref(row.session_id)}>{t("Open the run", "Lauf öffnen")}</a>
              ) : null}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
