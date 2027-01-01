import { Fragment } from "react";
import { AdminTaskRunDetail } from "./AdminTaskRunDetail";
import { knownRunError } from "./actionRunError";
import { queueWaitReasonText } from "./queueWaitReason";
import type { PanelTaskRunRow } from "./taskTypes";
import { formatDateTime } from "../../features/format/dateTime";

type AdminTaskRunRowProps = {
  run: PanelTaskRunRow;
  taskId: string;
  expandedRun: string | null;
  setExpandedRun: (value: string | null) => void;
  statusColor: Record<string, string>;
  taskPaused?: boolean;
  cancellingRun: string | null;
  handleCancelRun: (taskId: string, runId: string) => Promise<void>;
};

function formatRunDuration(run: PanelTaskRunRow) {
  if (run.duration_seconds == null) {
    return run.status === "running" ? "running…" : "—";
  }
  if (run.duration_seconds >= 60) {
    return `${Math.floor(run.duration_seconds / 60)}m ${Math.round(run.duration_seconds % 60)}s`;
  }
  return `${run.duration_seconds.toFixed(1)}s`;
}

// The queue position the server reports. A wait estimate is shown only when it is
// positive; the stored default of 0 is not an estimate.
function formatQueue(run: PanelTaskRunRow) {
  if (run.queue_priority == null) return "—";
  const parts = [`p${run.queue_priority}`];
  if (run.status === "queued") {
    parts.push("waiting");
    const domain = run.queue_required_domain?.trim();
    if (domain && domain !== "any") parts.push(`needs a ${domain} worker`);
    const reason = queueWaitReasonText(run);
    if (reason) parts.push(reason);
  }
  if (
    typeof run.estimated_wait_seconds === "number" &&
    run.estimated_wait_seconds > 0
  ) {
    parts.push(`~${run.estimated_wait_seconds}s`);
  }
  return parts.join(" · ");
}

function formatRunStart(run: PanelTaskRunRow) {
  if (run.started_at) {
    return formatDateTime(run.started_at);
  }
  if (run.queued_at) {
    return `Queued ${formatDateTime(run.queued_at)}`;
  }
  return "—";
}

function RunIdCell({ run }: { run: PanelTaskRunRow }) {
  return (
    <td>
      <code className="task-run__id">{run.id.slice(0, 8)}</code>
      {run.session_id ? (
        <a
          href={`/chat?session_id=${run.session_id}`}
          target="_blank"
          rel="noopener noreferrer"
          className="task-run__session-link"
          title="Open chat"
          onClick={(event) => event.stopPropagation()}
        >
          ↗
        </a>
      ) : null}
    </td>
  );
}

function RunStatusCell({ status, color }: { status: PanelTaskRunRow["status"]; color: string | undefined }) {
  return (
    <td>
      <span
        className="task-run__status"
        style={{ color: color || "var(--muted-strong)" }}
      >
        {status === "running" ? (
          <span className="task-run__spinner" />
        ) : null}
        {status}
      </span>
    </td>
  );
}

// A known refusal shows its cause; anything else the original text.
function RunErrorCell({ run }: { run: PanelTaskRunRow }) {
  const knownError = knownRunError(run);
  return (
    <td
      className={`task-run__error${knownError ? " action-run-error__cell--known" : ""}`}
    >
      {knownError
        ? knownError.summary
        : run.error
          ? run.error.slice(0, 60)
          : "—"}
    </td>
  );
}

// The cell stops propagation, so its toggle fires once; the row keeps its mouse toggle.
function RunActionsCell({ run, expanded, detailId, cancelling, onCancel, onToggle }: {
  run: PanelTaskRunRow;
  expanded: boolean;
  detailId: string;
  cancelling: boolean;
  onCancel: () => void;
  onToggle: () => void;
}) {
  return (
    <td onClick={(event) => event.stopPropagation()}>
      {run.status === "running" || run.status === "queued" ? (
        <button
          type="button"
          className="admin-panel__danger-btn"
          style={{ fontSize: "var(--ds-text-xs)", padding: "0.2rem 0.5rem" }}
          disabled={cancelling}
          onClick={onCancel}
        >
          {cancelling ? "…" : "Cancel"}
        </button>
      ) : null}
      <button
        type="button"
        className="admin-panel__icon-btn action-run-error__toggle"
        style={{ fontSize: "var(--ds-text-2xs)", marginLeft: "0.25rem" }}
        aria-expanded={expanded}
        aria-controls={expanded ? detailId : undefined}
        aria-label={expanded ? "Hide run details" : "Show run details"}
        title={expanded ? "Hide run details" : "Show run details"}
        onClick={onToggle}
      >
        {expanded ? "▲" : "▼"}
      </button>
    </td>
  );
}

export function AdminTaskRunRow({
  run,
  taskId,
  expandedRun,
  setExpandedRun,
  statusColor,
  taskPaused = false,
  cancellingRun,
  handleCancelRun,
}: AdminTaskRunRowProps) {
  const isRunExpanded = expandedRun === run.id;
  const toggleRun = () => setExpandedRun(isRunExpanded ? null : run.id);
  const detailId = `task-run-detail-${run.id}`;

  return (
    <Fragment>
      <tr
        className={`${run.status === "running" ? "task-run--active" : ""} task-run--clickable`}
        style={{ cursor: "pointer" }}
        onClick={toggleRun}
      >
        <RunIdCell run={run} />
        <RunStatusCell status={run.status} color={statusColor[run.status]} />
        <td className="admin-panel__cell--muted">{formatQueue(run)}</td>
        <td className="admin-panel__cell--muted">{formatRunStart(run)}</td>
        <td className="admin-panel__cell--muted">{formatRunDuration(run)}</td>
        <RunErrorCell run={run} />
        <RunActionsCell
          run={run}
          expanded={isRunExpanded}
          detailId={detailId}
          cancelling={cancellingRun === run.id}
          onCancel={() => void handleCancelRun(taskId, run.id)}
          onToggle={toggleRun}
        />
      </tr>
      {isRunExpanded ? (
        <tr className="task-run__detail-row" id={detailId}>
          <AdminTaskRunDetail run={run} taskPaused={taskPaused} />
        </tr>
      ) : null}
    </Fragment>
  );
}
