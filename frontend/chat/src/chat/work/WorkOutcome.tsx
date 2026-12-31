import { useEffect, useState } from "react";

import { text, useLocale, type Locale } from "../../i18n/index";
import { DataTable, type DataTableColumn } from "../../layout/DataTable";
import { readJson } from "../../features/api/chatApiClient";
import {
  hasOutcome,
  percentText,
  readWorkspaceOutcome,
  workspaceOutcomesPath,
  type EpicOutcome,
  type Outcome,
  type WorkspaceOutcome,
} from "./outcomeViewModel";
import { outcomeFactsText, outcomeLeadText } from "./workOutcomeText";

// Counted when merges, reviews and checks happen; a run's later history never changes a number shown here.
export function OutcomeFacts({ outcome, label }: { outcome: Outcome; label: string }) {
  const locale = useLocale();
  if (!hasOutcome(outcome)) {
    return (
      <p className="work-epics__note" data-testid="work-outcome-empty">
        {text(locale, `No merged change in the last ${outcome.days} days yet.`,
          `In den letzten ${outcome.days} Tagen wurde noch keine Änderung gemergt.`)}
      </p>
    );
  }
  return (
    <dl className="work-outcome__facts" aria-label={label} data-testid="work-outcome">
      {outcomeFactsText(locale, outcome).map((fact) => (
        <div key={fact.label} className="work-outcome__fact">
          <dt>{fact.label}</dt>
          <dd className="work-outcome__value">{fact.value}</dd>
          <dd className="work-outcome__detail">{fact.detail}</dd>
        </div>
      ))}
    </dl>
  );
}

const epicColumns = (locale: Locale): DataTableColumn<EpicOutcome>[] => [
  { key: "epic", header: "Epic", render: (epic) => epic.epicKey, grow: true, nowrap: true },
  { key: "merged", header: text(locale, "Merged", "Gemergt"), render: (epic) => epic.merged, align: "end" },
  { key: "first", header: text(locale, "First pass", "Im ersten Durchgang"), render: (epic) => percentText(epic.firstPassRate), align: "end" },
  { key: "lead", header: text(locale, "Lead time", "Durchlaufzeit"), render: (epic) => outcomeLeadText(locale, epic.leadHoursAvg),
    align: "end", nowrap: true },
  { key: "reverted", header: text(locale, "Reverted", "Zurückgenommen"), render: (epic) => epic.reverted, align: "end" },
];

export function WorkspaceOutcomeSection({ workspaceId, reloadKey }: { workspaceId: string; reloadKey?: string | number }) {
  const locale = useLocale();
  const [outcome, setOutcome] = useState<WorkspaceOutcome | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setOutcome(null);
    setFailed(false);
    readJson<unknown>(workspaceOutcomesPath(workspaceId))
      .then((payload) => { if (!cancelled) setOutcome(readWorkspaceOutcome(payload)); })
      .catch(() => { if (!cancelled) setFailed(true); });
    return () => {
      cancelled = true;
    };
  }, [workspaceId, reloadKey, attempt]);

  if (!outcome && !failed) return null;
  return (
    <section className="work-epics__epic work-outcome--workspace" data-testid="work-outcome-workspace"
      aria-label={text(locale, "Workspace outcome", "Ergebnis des Workspace")}>
      <span className="work-epics__eyebrow">{text(locale, "Outcome in this Workspace", "Ergebnis in diesem Workspace")}</span>
      {failed ? (
        <div className="work-area__error work-epics__error" role="alert">
          <span>{text(locale, "The Workspace's outcomes could not be loaded.", "Die Ergebnisse des Workspace konnten nicht geladen werden.")}</span>
          <button type="button" className="work-area__button" onClick={() => setAttempt((value) => value + 1)}>
            {text(locale, "Try again", "Erneut versuchen")}
          </button>
        </div>
      ) : null}
      {outcome ? <OutcomeFacts outcome={outcome} label={text(locale, "Workspace outcome", "Ergebnis des Workspace")} /> : null}
      {outcome?.epics.length ? (
        <DataTable label={text(locale, "Outcome per epic", "Ergebnis je Epic")} columns={epicColumns(locale)} rows={outcome.epics}
          rowKey={(epic) => epic.epicKey} testId="work-outcome-epics" />
      ) : null}
    </section>
  );
}
