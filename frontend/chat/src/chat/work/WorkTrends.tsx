import { useEffect, useState } from "react";

import { text, useLocale } from "../../i18n/index";
import { readJson } from "../../features/api/chatApiClient";
import {
  barHeights,
  readWorkspaceTrends,
  total,
  workspaceTrendsPath,
  type MonthTrends,
  type TrendSubject,
  type WorkspaceTrends,
} from "./trendViewModel";
import { trendChangeText, trendSubjectText } from "./workTrendsText";

function WeekBars({ subject, weeks }: { subject: TrendSubject; weeks: string[] }) {
  const locale = useLocale();
  const heights = barHeights(subject.opened);
  return (
    <span className="work-trends__bars" aria-hidden="true">
      {heights.map((height, index) => (
        <span key={weeks[index] ?? index} className="work-trends__bar" style={{ height: `${Math.max(height, 4)}%` }}
          title={`${text(locale, "Week of", "Woche ab")} ${weeks[index]}: ${subject.opened[index]}`} />
      ))}
    </span>
  );
}

function TrendRows({ title, subjects, weeks, unit }: { title: string; subjects: TrendSubject[]; weeks: string[];
  unit: string }) {
  const locale = useLocale();
  if (!subjects.length) return null;
  return (
    <>
      <h2 className="work-trends__title">{title}</h2>
      <ul className="work-trends__rows">
        {subjects.map((subject) => (
          <li key={subject.key} className="work-trends__row" data-testid="work-trends-row">
            <span className="work-trends__name">{trendSubjectText(locale, subject)}</span>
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
  const locale = useLocale();
  const [trends, setTrends] = useState<WorkspaceTrends | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setTrends(null);
    setFailed(false);
    readJson<unknown>(workspaceTrendsPath(workspaceId))
      .then((payload) => { if (!cancelled) setTrends(readWorkspaceTrends(payload)); })
      .catch(() => { if (!cancelled) setFailed(true); });
    return () => {
      cancelled = true;
    };
  }, [workspaceId, reloadKey, attempt]);

  if (!trends && !failed) return null;
  const empty = trends && !trends.team && !trends.people.length && !trends.customers.length;
  const weekCount = trends?.weeks.length ?? 12;
  return (
    <section className="work-epics__epic work-outcome--workspace" data-testid="work-trends"
      aria-label={text(locale, "Workspace trends", "Trends des Workspace")}>
      <span className="work-epics__eyebrow">{text(locale, `Trends over ${weekCount} weeks`, `Trends über ${weekCount} Wochen`)}</span>
      {failed ? (
        <div className="work-area__error work-epics__error" role="alert">
          <span>{text(locale, "The Workspace's trends could not be loaded.", "Die Trends des Workspace konnten nicht geladen werden.")}</span>
          <button type="button" className="work-area__button" onClick={() => setAttempt((value) => value + 1)}>
            {text(locale, "Try again", "Erneut versuchen")}
          </button>
        </div>
      ) : null}
      {empty ? (
        <p className="work-epics__note" data-testid="work-trends-empty">
          {text(locale, "No Work item counted in these weeks yet.", "In diesen Wochen wurde noch kein Vorgang gezählt.")}
        </p>
      ) : null}
      {trends?.team ? (
        <TrendRows title={text(locale, "The team", "Das Team")} weeks={trends.weeks} unit={text(locale, "new", "neu")}
          subjects={[{ ...trends.team, label: text(locale, "New items", "Neue Vorgänge") }]} />
      ) : null}
      {trends ? (
        <TrendRows title={text(locale, "Load per person", "Auslastung je Person")} subjects={trends.people} weeks={trends.weeks}
          unit={text(locale, "taken on", "übernommen")} />
      ) : null}
      {trends ? (
        <TrendRows title={text(locale, "Requests per customer", "Anfragen je Kunde")} subjects={trends.customers} weeks={trends.weeks}
          unit={text(locale, "requests", "Anfragen")} />
      ) : null}
    </section>
  );
}

export function BriefTrends({ trends }: { trends: MonthTrends }) {
  const locale = useLocale();
  const { days, team, customers } = trends;
  const title = text(locale, "Team trends", "Trends im Team");
  return (
    <section aria-label={title} data-testid="work-flows-trends">
      <h3>{title}</h3>
      <p className="work-flows__item-facts">
        {text(locale,
          `The last ${days} days, the ${days} before in brackets: opened ${team.opened.now} (${team.opened.before}), `
            + `closed ${team.closed.now} (${team.closed.before}), blocked ${team.blocked.now} (${team.blocked.before}).`,
          `Die letzten ${days} Tage, die ${days} davor in Klammern: eröffnet ${team.opened.now} (${team.opened.before}), `
            + `geschlossen ${team.closed.now} (${team.closed.before}), blockiert ${team.blocked.now} (${team.blocked.before}).`)}
      </p>
      {customers.length ? (
        <ul className="work-flows__items">
          {customers.map((row) => (
            <li key={row.key} data-testid="work-flows-trend">
              <strong>{trendSubjectText(locale, row)}</strong>: {trendChangeText(locale, row)}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
