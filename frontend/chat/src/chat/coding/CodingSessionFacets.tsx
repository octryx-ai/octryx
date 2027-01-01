import { useLocale } from "../../i18n/index";
import { facetOptions, phaseTitle, type SessionFacets } from "./codingSessionFilters";
import { sessionsText } from "./codingSessionsGerman";
import type { CodingSessionSummary } from "./codingTypes";

type FacetsProps = { sessions: CodingSessionSummary[]; facets: SessionFacets; onChange: (facets: SessionFacets) => void };

export function CodingSessionFacets({ sessions, facets, onChange }: FacetsProps) {
  const locale = useLocale();
  const { phases, repositories } = facetOptions(sessions);
  if (phases.length < 2 && repositories.length < 2) return null;
  return (
    <div className="coding-session-facets" role="group" aria-label={sessionsText(locale, "Filter sessions")}>
      <label className="coding-session-facets__field">
        <span>{sessionsText(locale, "Phase")}</span>
        <select className="admin-users__toolbar-select" value={facets.phase}
          onChange={(event) => onChange({ ...facets, phase: event.target.value })}>
          <option value="">{sessionsText(locale, "All phases")}</option>
          {phases.map((phase) => <option key={phase} value={phase}>{phaseTitle(phase, locale)}</option>)}
        </select>
      </label>
      <label className="coding-session-facets__field">
        <span>{sessionsText(locale, "Repository")}</span>
        <select className="admin-users__toolbar-select" value={facets.repository}
          onChange={(event) => onChange({ ...facets, repository: event.target.value })}>
          <option value="">{sessionsText(locale, "All repositories")}</option>
          {repositories.map((name) => <option key={name} value={name}>{name}</option>)}
        </select>
      </label>
    </div>
  );
}

export function CodingNoFacetMatch({ onClear }: { onClear: () => void }) {
  const locale = useLocale();
  return (
    <div className="work-empty" role="status">
      <h2>{sessionsText(locale, "No coding session matches these filters")}</h2>
      <button type="button" className="work-area__button" onClick={onClear}>{sessionsText(locale, "Clear filters")}</button>
    </div>
  );
}

// Without any session read, the error offers the next step itself; it never stands beside a first-run hint.
export function CodingSessionsError({ error, onRetry }: { error: string; onRetry: (() => void) | null }) {
  const locale = useLocale();
  return (
    <div className="work-area__error work-runs__error" role="alert">
      <span>{sessionsText(locale, error)}</span>
      {onRetry ? <button type="button" className="work-area__button" onClick={onRetry}>{sessionsText(locale, "Load again")}</button> : null}
    </div>
  );
}
