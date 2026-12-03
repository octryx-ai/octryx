import { useEffect, useState } from "react";

import { DataTable, type DataTableColumn } from "../../layout/DataTable";
import { readJson } from "../chatApiClient";
import {
  hasOutcome,
  leadText,
  outcomeFacts,
  percentText,
  readWorkspaceOutcome,
  workspaceOutcomesPath,
  type EpicOutcome,
  type Outcome,
  type WorkspaceOutcome,
} from "./outcomeViewModel";

// Counted when merges, reviews and checks happen; a run's later history never changes a number shown here.
export function OutcomeFacts({ outcome, label }: { outcome: Outcome; label: string }) {
  if (!hasOutcome(outcome)) {
    return <p className="work-epics__note" data-testid="work-outcome-empty">No merged change in the last {outcome.days} days yet.</p>;
  }
  return (
    <dl className="work-outcome__facts" aria-label={label} data-testid="work-outcome">
      {outcomeFacts(outcome).map((fact) => (
        <div key={fact.label} className="work-outcome__fact">
          <dt>{fact.label}</dt>
          <dd className="work-outcome__value">{fact.value}</dd>
          <dd className="work-outcome__detail">{fact.detail}</dd>
        </div>
      ))}
    </dl>
  );
}

const EPIC_COLUMNS: DataTableColumn<EpicOutcome>[] = [
  { key: "epic", header: "Epic", render: (epic) => epic.epicKey, grow: true, nowrap: true },
  { key: "merged", header: "Merged", render: (epic) => epic.merged, align: "end" },
  { key: "first", header: "First pass", render: (epic) => percentText(epic.firstPassRate), align: "end" },
  { key: "lead", header: "Lead time", render: (epic) => leadText(epic.leadHoursAvg), align: "end", nowrap: true },
  { key: "reverted", header: "Reverted", render: (epic) => epic.reverted, align: "end" },
];

export function WorkspaceOutcomeSection({ workspaceId, reloadKey }: { workspaceId: string; reloadKey?: string | number }) {
  const [outcome, setOutcome] = useState<WorkspaceOutcome | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    setOutcome(null);
    setError("");
    readJson<unknown>(workspaceOutcomesPath(workspaceId))
      .then((payload) => { if (!cancelled) setOutcome(readWorkspaceOutcome(payload)); })
      .catch(() => { if (!cancelled) setError("The Workspace's outcomes could not be loaded."); });
    return () => {
      cancelled = true;
    };
  }, [workspaceId, reloadKey]);

  if (!outcome && !error) return null;
  return (
    <section className="work-epics__epic work-outcome--workspace" aria-label="Workspace outcome" data-testid="work-outcome-workspace">
      <span className="work-epics__eyebrow">Outcome in this Workspace</span>
      {error ? <p className="work-area__error" role="alert">{error}</p> : null}
      {outcome ? <OutcomeFacts outcome={outcome} label="Workspace outcome" /> : null}
      {outcome?.epics.length ? (
        <DataTable label="Outcome per epic" columns={EPIC_COLUMNS} rows={outcome.epics} rowKey={(epic) => epic.epicKey}
          testId="work-outcome-epics" />
      ) : null}
    </section>
  );
}
