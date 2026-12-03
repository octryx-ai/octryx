import { useEffect, useState } from "react";

import { readJson } from "../chatApiClient";
import {
  barHeights,
  changeText,
  readWorkspaceTrends,
  subjectName,
  total,
  workspaceTrendsPath,
  type MonthTrends,
  type TrendSubject,
  type WorkspaceTrends,
} from "./trendViewModel";

function WeekBars({ subject, weeks }: { subject: TrendSubject; weeks: string[] }) {
  const heights = barHeights(subject.opened);
  return (
    <span className="work-trends__bars" aria-hidden="true">
      {heights.map((height, index) => (
        <span key={weeks[index] ?? index} className="work-trends__bar" style={{ height: `${Math.max(height, 4)}%` }}
          title={`Week of ${weeks[index]}: ${subject.opened[index]}`} />
      ))}
    </span>
  );
}

function TrendRows({ title, subjects, weeks, unit }: { title: string; subjects: TrendSubject[]; weeks: string[];
  unit: string }) {
  if (!subjects.length) return null;
  return (
    <>
      <h4 className="work-trends__title">{title}</h4>
      <ul className="work-trends__rows">
        {subjects.map((subject) => (
          <li key={subject.key} className="work-trends__row" data-testid="work-trends-row">
            <span className="work-trends__name">{subjectName(subject)}</span>
            <WeekBars subject={subject} weeks={weeks} />
            <span className="work-trends__total">{total(subject.opened)} {unit}</span>
          </li>
        ))}
      </ul>
    </>
  );
}

// Counted when Work items change; a person or customer is named here only where a recent item still names them.
export function WorkspaceTrendsSection({ workspaceId, reloadKey }: { workspaceId: string; reloadKey?: string | number }) {
  const [trends, setTrends] = useState<WorkspaceTrends | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    setTrends(null);
    setError("");
    readJson<unknown>(workspaceTrendsPath(workspaceId))
      .then((payload) => { if (!cancelled) setTrends(readWorkspaceTrends(payload)); })
      .catch(() => { if (!cancelled) setError("The Workspace's trends could not be loaded."); });
    return () => {
      cancelled = true;
    };
  }, [workspaceId, reloadKey]);

  if (!trends && !error) return null;
  const empty = trends && !trends.team && !trends.people.length && !trends.customers.length;
  return (
    <section className="work-epics__epic work-outcome--workspace" aria-label="Workspace trends" data-testid="work-trends">
      <span className="work-epics__eyebrow">Trends over {trends?.weeks.length ?? 12} weeks</span>
      {error ? <p className="work-area__error" role="alert">{error}</p> : null}
      {empty ? <p className="work-epics__note" data-testid="work-trends-empty">No Work item counted in these weeks yet.</p> : null}
      {trends?.team ? (
        <TrendRows title="The team" subjects={[{ ...trends.team, label: "New items" }]} weeks={trends.weeks} unit="new" />
      ) : null}
      {trends ? <TrendRows title="Load per person" subjects={trends.people} weeks={trends.weeks} unit="taken on" /> : null}
      {trends ? (
        <TrendRows title="Requests per customer" subjects={trends.customers} weeks={trends.weeks} unit="requests" />
      ) : null}
    </section>
  );
}

export function BriefTrends({ trends }: { trends: MonthTrends }) {
  const team = trends.team;
  return (
    <section aria-label="Team trends" data-testid="work-flows-trends">
      <h3>Team trends</h3>
      <p className="work-flows__item-facts">
        The last {trends.days} days, the {trends.days} before in brackets: opened {team.opened.now} ({team.opened.before}),
        closed {team.closed.now} ({team.closed.before}), blocked {team.blocked.now} ({team.blocked.before}).
      </p>
      {trends.customers.length ? (
        <ul className="work-flows__items">
          {trends.customers.map((row) => (
            <li key={row.key} data-testid="work-flows-trend">
              <strong>{subjectName(row)}</strong>: {changeText(row)}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
