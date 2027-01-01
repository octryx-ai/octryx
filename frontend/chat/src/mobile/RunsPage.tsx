// Runs: the workflow runs of the chosen Workspace (Work › Runs' rows), what waits for the person first, and starting
// a new one. Tapping a run opens its view (steps, Parallel work, the decision it waits for).

import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { StatusLabel } from "../layout/StatusLabel";
import { Icon } from "./icons";
import { loadRuns } from "./mobileApi";
import { type MobileError } from "./mobileSession";
import { runLineText } from "./engineSeatModel";
import { shortTime } from "./mobileUsageModel";
import { LoadProblem } from "./LoadProblem";
import {
  defaultRunFilter, readRunRows, runCounts, runMatches, RUN_FILTERS, waitingFirst, type RunFilter, type RunListRow,
} from "./mobileRuns";
import { TabHeader } from "./PageHeader";
import { keepRunFilter, keptRunFilter } from "./pageViewMemory";
import { useRefreshEvent } from "./pullToRefresh";

const POLL_MS = 15000;

const EMPTY: Record<RunFilter, string> = {
  needs: "No run waits for you.",
  active: "No run is going on.",
  finished: "No finished run yet.",
  all: "No runs in this Workspace yet.",
};

/** The Workspace's runs, refreshed while the page shows; a refusal removes the rows already shown. */
function useRunRows(workspace: string) {
  const [rows, setRows] = useState<RunListRow[] | null>(null);
  const [filter, setFilter] = useState<RunFilter | null>(() => keptRunFilter(workspace));
  const [error, setError] = useState("");
  const [refused, setRefused] = useState(false);

  const asked = useRef(0);

  const load = useCallback(async () => {
    const ticket = ++asked.current;
    try {
      const next = readRunRows(await loadRuns(workspace));
      if (ticket !== asked.current) return; // another Workspace or a newer refresh was asked for
      setRows(next);
      setFilter((current) => current ?? defaultRunFilter(next));
      setError("");
    } catch (reason) {
      if (ticket !== asked.current) return;
      const denied = (reason as MobileError).status === 403;
      if (denied) setRows(null);
      setRefused(denied);
      setError(denied ? "Your role does not show workflow runs." : "The runs could not be loaded.");
    }
  }, [workspace]);
  useRefreshEvent(load);
  useEffect(() => {
    setRows(null);
    setFilter(keptRunFilter(workspace));
    setError("");
    void load();
    const timer = window.setInterval(() => !document.hidden && void load(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [load, workspace]);
  return { rows, filter, setFilter, error, retry: refused ? undefined : load };
}

function OperationsRow({ onOpen }: { onOpen: () => void }) {
  return (
    <ul className="m-rows m-group">
      <li>
        <button type="button" className="m-row m-row-icon" onClick={onOpen} data-testid="m-runs-operations">
          <span className="m-row-glyph" aria-hidden="true">
            <Icon name="pulse" size={20} />
          </span>
          <span className="m-row-text">
            <b>Operations</b>
            <span>Where each run works, and what is stuck</span>
          </span>
          <Icon name="chevronRight" size={18} className="m-row-chevron" />
        </button>
      </li>
    </ul>
  );
}

function RunFilterBar({
  rows,
  active,
  onChoose,
}: {
  rows: RunListRow[];
  active: RunFilter;
  onChoose: (filter: RunFilter) => void;
}) {
  const counts = useMemo(() => runCounts(rows), [rows]);
  return (
    <div className="m-segment" role="group" aria-label="Which runs">
      {RUN_FILTERS.map((item) => (
        <button key={item.key} type="button" aria-pressed={active === item.key} onClick={() => onChoose(item.key)}>
          {item.label}
          {counts[item.key] > 0 && <span className="m-segment-count">{counts[item.key]}</span>}
        </button>
      ))}
    </div>
  );
}

function RunRow({ row, onOpen }: { row: RunListRow; onOpen: (row: RunListRow) => void }) {
  return (
    <li>
      <button type="button" className="m-row m-row-run" onClick={() => onOpen(row)}>
        <span className="m-row-text">
          <b>{row.subject}</b>
          <span>{[row.workflow, row.step].filter(Boolean).join(" · ")}</span>
          {row.line && <span data-testid="m-run-line">{runLineText(row.line)}</span>}
          <span className="m-row-status">
            <StatusLabel label={row.label} tone={row.tone} />
          </span>
        </span>
        <span className="m-when">{shortTime(row.updatedAt)}</span>
      </button>
    </li>
  );
}

function NoRuns({ filter, onStart }: { filter: RunFilter; onStart: () => void }) {
  return (
    <div className="m-empty">
      <p>{EMPTY[filter]}</p>
      {filter === "all" && (
        <button type="button" className="m-secondary" onClick={onStart}>
          Start a run
        </button>
      )}
    </div>
  );
}

export function RunsPage({
  workspace,
  switcher,
  onOpen,
  onStart,
  onOperations,
}: {
  workspace: string;
  switcher: ReactNode;
  onOpen: (row: RunListRow) => void;
  onStart: () => void;
  // Operations: what runs where right now, what is stuck (all of the person's scope, not only this list).
  onOperations?: () => void;
}) {
  const { rows, filter, setFilter, error, retry } = useRunRows(workspace);
  const active = filter ?? "needs";
  const shown = waitingFirst((rows ?? []).filter((row) => runMatches(row, active)));
  const choose = (next: RunFilter) => {
    keepRunFilter(workspace, next);
    setFilter(next);
  };
  const open = (row: RunListRow) => {
    keepRunFilter(workspace, active);
    onOpen(row);
  };

  return (
    <>
      <TabHeader
        title="Runs"
        switcher={switcher}
        actions={
          <button type="button" className="m-pill-button" onClick={onStart}>
            <Icon name="plus" size={18} />
            Start run
          </button>
        }
      />
      <main className="m-body">
        {onOperations && <OperationsRow onOpen={onOperations} />}
        <RunFilterBar rows={rows ?? []} active={active} onChoose={choose} />
        {error && <LoadProblem text={error} onRetry={retry} />}
        {rows === null && !error && <p className="m-empty">Loading…</p>}
        {rows !== null && shown.length === 0 && <NoRuns filter={active} onStart={onStart} />}
        <ul className="m-rows m-group">
          {shown.map((row) => (
            <RunRow key={row.id} row={row} onOpen={open} />
          ))}
        </ul>
      </main>
    </>
  );
}
