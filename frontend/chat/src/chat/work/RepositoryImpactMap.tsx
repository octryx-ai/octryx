import { useRef, useState, type ReactNode } from "react";

import { text, useLocale, type Locale } from "../../i18n/index";
import { Badge } from "./WorkAreaViews";
import { ExternalEvidenceLink } from "./WorkItemDetailParts";
import type { WorkChangeUnit, WorkPullRequest } from "./workPullRequestTypes";
import { branchBrowseUrl, gapCountText, repositoryImpactRows, type RepositoryImpactRow } from "./workRepositoryImpact";

const GAPS_DE: Record<string, string> = {
  "Pull request": "Pull Request", Reviewers: "Reviewer", "Repository profile": "Repository-Profil",
};

const gapName = (locale: Locale, gap: string) => text(locale, gap, GAPS_DE[gap] ?? gap);

function gapCount(locale: Locale, count: number): string {
  const german = count === 0 ? "Keine Lücken" : `${count} ${count === 1 ? "Lücke" : "Lücken"}`;
  return text(locale, gapCountText(count), german);
}

// Code impact: the item and the repositories it changes as a small graph, and the same repositories as a list with
// branch, pull request, tests and reviewers. "Gaps" filters both; choosing a repository marks it in both.
export function RepositoryImpactMap({ itemKey, changeUnits, pullRequests }: {
  itemKey: string;
  changeUnits: WorkChangeUnit[];
  pullRequests: WorkPullRequest[];
}) {
  const locale = useLocale();
  const [gapsOnly, setGapsOnly] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const units = useRef<Record<string, HTMLElement | null>>({});
  if (changeUnits.length === 0) return null;

  const all = repositoryImpactRows(changeUnits, pullRequests);
  const withGaps = all.filter((row) => row.gaps.length > 0);
  const rows = gapsOnly ? withGaps : all;
  const select = (id: string) => {
    setSelected((current) => (current === id ? null : id));
    units.current[id]?.scrollIntoView?.({ block: "nearest" });
  };

  return (
    <div className="work-impact-map">
      <div className="work-impact-map__filter" role="group" aria-label={text(locale, "Filter repositories", "Repositories filtern")}>
        <button type="button" className={`work-area__button ${gapsOnly ? "" : "is-active"}`} aria-pressed={!gapsOnly}
          onClick={() => setGapsOnly(false)}>
          {`${text(locale, "All", "Alle")} · ${all.length}`}
        </button>
        <button type="button" className={`work-area__button ${gapsOnly ? "is-active" : ""}`} aria-pressed={gapsOnly}
          onClick={() => setGapsOnly(true)}>
          {`${text(locale, "Gaps", "Lücken")} · ${withGaps.length}`}
        </button>
      </div>
      {rows.length === 0 ? (
        <p className="work-detail__empty">{text(locale, "No repository has a gap.", "Kein Repository hat eine Lücke.")}</p>
      ) : (
        <>
          <ImpactGraph itemKey={itemKey} rows={rows} selected={selected} onSelect={select} locale={locale} />
          {rows.map((row) => (
            <article key={row.unit.id} className="work-impact-map__unit" data-testid="work-impact-unit"
              data-selected={selected === row.unit.id || undefined} ref={(node) => { units.current[row.unit.id] = node; }}>
              <RepositoryImpact row={row} locale={locale} />
            </article>
          ))}
        </>
      )}
    </div>
  );
}

function ImpactGraph({ itemKey, rows, selected, onSelect, locale }: {
  itemKey: string;
  rows: RepositoryImpactRow[];
  selected: string | null;
  onSelect: (id: string) => void;
  locale: Locale;
}) {
  return (
    <div className="work-impact-graph" role="group"
      aria-label={text(locale, `Repositories changed by ${itemKey}`, `Durch ${itemKey} geänderte Repositories`)}>
      <span className="work-impact-graph__item">{itemKey}</span>
      <ul className="work-impact-graph__repositories">
        {rows.map(({ unit, gaps }) => (
          <li key={unit.id}>
            <button type="button" className={`work-area__button work-impact-graph__node ${gaps.length ? "has-gaps" : ""}`}
              data-testid="work-impact-node" aria-pressed={selected === unit.id} onClick={() => onSelect(unit.id)}>
              <span>{unit.repository_name}</span>
              <small>{gapCount(locale, gaps.length)}</small>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function RepositoryImpact({ row: { unit, pullRequest, pullRequestUrl, reviewers, gaps }, locale }: { row: RepositoryImpactRow; locale: Locale }) {
  const notConfigured = text(locale, "Not configured", "Nicht konfiguriert");
  return (
    <>
      <header>
        <strong><ExternalEvidenceLink href={pullRequest?.repository_url} label={unit.repository_name} /></strong>
        <Badge value={unit.status} />
      </header>
      {gaps.length > 0 ? (
        <p className="work-impact-map__gaps">
          {`${text(locale, "Missing", "Es fehlt")}: ${gaps.map((gap) => gapName(locale, gap)).join(", ")}`}
        </p>
      ) : null}
      <dl className="work-impact-map__route">
        <ImpactStep label="Branch" value={
          <ExternalEvidenceLink href={branchBrowseUrl(pullRequest?.repository_url, unit.branch_name)}
            label={unit.branch_name || text(locale, "Not planned", "Nicht geplant")} />
        } />
        <ImpactStep label="PR" value={
          <ExternalEvidenceLink href={pullRequestUrl} label={pullRequestUrl || text(locale, "Not linked", "Nicht verknüpft")} />
        } />
        <ImpactStep label="Tests" value={unit.validation_commands.join(", ") || notConfigured} />
        <ImpactStep label={text(locale, "Reviewers", "Reviewer")} value={reviewers.join(", ") || notConfigured} />
      </dl>
      {unit.scope ? <p>{unit.scope}</p> : null}
      {unit.expected_paths.length > 0 ? (
        <div className="work-impact-map__chips">
          {unit.expected_paths.map((path) => <span key={path}>{path}</span>)}
        </div>
      ) : null}
      {unit.missing_profile_fields.length > 0 ? (
        <div className="work-impact-map__missing">
          {text(locale, "Missing profile data", "Fehlende Profildaten")}: {unit.missing_profile_fields.join(", ")}
        </div>
      ) : null}
    </>
  );
}

function ImpactStep({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}
