// The header over one search's hits: how many there are, the filter toggle, what the filters show, the searched scope
// and the timing.
import type { RefObject } from "react";
import type { SearchScope } from "../../../../features/workspaceKnowledge/knowledgeSearchPresenter";
import type { SearchResult } from "../../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { text, useLocale } from "../../../../i18n/index";
import { searchTimingSummary, searchTimingText } from "./searchProgress";
import { countText, scopeText } from "./searchText";

type FilterToggle = {
  ref: RefObject<HTMLButtonElement>;
  offered: boolean;
  open: boolean;
  // How many filters are chosen.
  active: number;
  onToggle: () => void;
};

export function KnowledgeSearchResultsHead({ id, query, total, kept, filters, scope, timings }: {
  id: string; query: string; total: number; kept: number; filters: FilterToggle;
  scope: SearchScope | null; timings: SearchResult["timings_ms"];
}) {
  const locale = useLocale();
  const timing = searchTimingSummary(timings, locale);
  const timingDetail = searchTimingText(timings, locale);
  const filterLabel = filters.open ? text(locale, "Hide filters", "Filter ausblenden") : text(locale, "Filters", "Filter");
  return (
    <div className="knowledge-search__results-head">
      <h2 id={`${id}-title`}>{countText(locale, total, query)}</h2>
      {filters.offered ? (
        <button ref={filters.ref} type="button" className="admin-panel__action-btn" aria-expanded={filters.open}
          aria-controls={`${id}-filters`} data-testid="search-filters-toggle" onClick={filters.onToggle}>
          {filterLabel}{!filters.open && filters.active ? ` (${filters.active})` : ""}
        </button>
      ) : null}
      {filters.active ? <p className="knowledge-search__hint" data-testid="search-shown">
        {text(locale, `Showing ${kept} of ${total} passages`, `${kept} von ${total} Textstellen angezeigt`)}</p> : null}
      {scope ? <p className="knowledge-search__hint" data-testid="search-result-scope">
        {text(locale, "Searched in", "Gesucht in")}: {scopeText(locale, scope)}</p> : null}
      {timing ? <p className="knowledge-search__hint" data-testid="search-timing" title={timingDetail || undefined}>{timing}</p> : null}
    </div>
  );
}
