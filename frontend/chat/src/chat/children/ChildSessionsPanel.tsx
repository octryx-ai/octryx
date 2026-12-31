import { useCallback, useEffect, useState } from "react";

import { chatSessionHref } from "../../features/workflowRun/workflowRunModel";
import { cancelChildSessions, loadChildSessions } from "./childSessionsClient";
import {
  CHILDREN_POLL_MS, costText, isActive, stateLabel, summaryText, type ChildSession,
} from "./childSessionsModel";

type Props = { sessionId?: string; refreshKey: string };

function ChildSessionRow({ child }: { child: ChildSession }) {
  return (
    <li data-testid="child-session">
      <a href={chatSessionHref(child.sessionId)}>{child.title}</a>{" "}
      <span>{stateLabel(child.state)}{child.readOnly ? " · read-only" : ""} · {costText(child)}</span>
      {child.paths.length ? <div className="sk-sub">Changes only {child.paths.join(", ")}</div> : null}
      {child.reason ? <div className="sk-sub">{child.reason}</div> : null}
      {child.report ? (
        <details><summary>Report</summary><pre>{child.report}</pre></details>
      ) : null}
    </li>
  );
}

// The child sessions this thread started on the server runners: state, cost against budget, report, Cancel.
export function ChildSessionsPanel({ sessionId, refreshKey }: Props) {
  const [children, setChildren] = useState<ChildSession[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!sessionId) return;
    try {
      setChildren(await loadChildSessions(sessionId));
    } catch {
      setChildren([]);
    }
  }, [sessionId]);
  useEffect(() => { void load(); }, [load, refreshKey]);
  // Children end between the parent's turns too: refresh while any of them still runs or waits.
  const active = children.some(isActive);
  useEffect(() => {
    if (!active) return undefined;
    const timer = window.setInterval(() => { void load(); }, CHILDREN_POLL_MS);
    return () => window.clearInterval(timer);
  }, [active, load]);

  if (!sessionId || children.length === 0) return null;
  const cancel = async () => {
    setBusy(true);
    setError("");
    try {
      await cancelChildSessions(sessionId);
      await load();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "The child sessions could not be cancelled.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="workflow-run-banner" data-testid="child-sessions" aria-label="Child sessions">
      <div className="sk-row">
        <strong>{summaryText(children)}</strong>
        {active ? (
          <button type="button" className="admin-panel__action-btn" data-testid="child-sessions-cancel" disabled={busy}
            onClick={() => void cancel()}>Cancel all</button>
        ) : null}
      </div>
      <ul>
        {children.map((child) => <ChildSessionRow key={child.sessionId} child={child} />)}
      </ul>
      {children.some((child) => child.reportWithheld) ? (
        <p className="sk-sub">Stopped: the reports were not sent to this chat. They are shown here.</p>
      ) : null}
      {error ? <p className="sk-err" role="alert">{error}</p> : null}
    </section>
  );
}
