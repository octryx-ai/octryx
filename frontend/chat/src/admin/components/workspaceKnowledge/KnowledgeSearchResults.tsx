import { useEffect, useId, useRef, useState } from "react";
import {
  entityLookupScope, lessRelevantStart, type SearchScope,
} from "../../../features/workspaceKnowledge/knowledgeSearchPresenter";
import type { EvidenceHit, SearchResult } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { activeFacetCount, applyFacets, NO_FACETS, type SearchFacets } from "../../../features/workspaceKnowledge/search/searchFacets";
import { text, useLocale } from "../../../i18n/index";
import { answerEvidenceKeys } from "./search/answerApi";
import { prepareAskInChat } from "./search/askInChat";
import { offeredFilters } from "./search/filterOptions";
import { KnowledgeAnswer } from "./search/KnowledgeAnswer";
import { KnowledgeHitGroups } from "./search/KnowledgeHitGroups";
import { KnowledgeHitPreview } from "./search/KnowledgeHitPreview";
import { KnowledgeRelatedEntities } from "./search/KnowledgeRelatedEntities";
import { KnowledgeActiveFilters, KnowledgeSearchFilters } from "./search/KnowledgeSearchFilters";
import { SearchAvailability, SearchError } from "./search/KnowledgeSearchNotices";
import { KnowledgeSearchProgress } from "./search/KnowledgeSearchProgress";
import { KnowledgeSearchResultsHead } from "./search/KnowledgeSearchResultsHead";
import { hitNumbers, presentedEvidence, presentHits } from "./search/searchFamilies";
import { noMatchText } from "./search/searchText";
import { queryTerms } from "./search/snippet";
import "./search/search-results.css";

type PresentedHits = ReturnType<typeof presentHits>;

export type SearchOutcome = {
  busy: boolean; error: string | null; errorState?: string | null; query: string; result: SearchResult | null;
};

function browserStore(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

// The answer of one search in one column: the filters open above the hits on request, the chosen ones stay visible as
// chips, and the hits use the full width; a chosen hit's preview opens as a side panel over them, on demand
// only. The per-mode availability is collapsed after the list. Above the hits a short answer cites the top
// hits by their numbers on the page. A reranked answer's low-relevance tail stays
// apart under "Less relevant", by order only, never with a score.
export function KnowledgeSearchResults({ workspaceId, search, isAdmin = false, scope = null, onRetry, onResetScope }: {
  workspaceId: string; search: SearchOutcome; isAdmin?: boolean;
  scope?: SearchScope | null; onRetry?: () => void; onResetScope?: () => void;
}) {
  const locale = useLocale();
  const id = useId();
  const filterToggle = useRef<HTMLButtonElement>(null);
  const [facets, setFacets] = useState<SearchFacets>(NO_FACETS);
  const [selected, setSelected] = useState<EvidenceHit | null>(null);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const evidence = search.result?.evidence ?? [];
  // A new query starts unfiltered and without a chosen preview; a new result of the same query keeps the chosen hit
  // when it is still there.
  const selectionKey = JSON.stringify([workspaceId, search.query, scope?.mode, scope?.products, scope?.version]);
  useEffect(() => { setFacets(NO_FACETS); setSelected(null); }, [selectionKey]);
  useEffect(() => {
    setSelected((current) => (current && evidence.some((hit) => hit.evidence_key === current.evidence_key) ? current : null));
    // Only a new result can drop the chosen hit.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search.result]);
  const tail = lessRelevantStart(evidence, search.result?.mode_states?.rerank);
  const leadingHits = applyFacets(tail === null ? evidence : evidence.slice(0, tail), facets);
  const trailingHits = applyFacets(tail === null ? [] : evidence.slice(tail), facets);
  const leading = presentHits(leadingHits);
  const trailing = presentHits(trailingHits, leading.length + 1);
  const lookup = entityLookupScope(scope, evidence);
  const offered = offeredFilters(evidence);
  // Removing a filter removes its own button, so the focus returns to the control that opens the filters.
  const dropFilter = (next: SearchFacets) => { setFacets(next); filterToggle.current?.focus(); };
  // Only the status, the error and the results header are announced; the list itself is read on demand.
  return (
    <div className="knowledge-search__outcome">
      <div aria-live="polite" aria-busy={search.busy}>
        {search.busy ? <KnowledgeSearchProgress /> : null}
        {search.error ? <SearchError error={search.error} errorState={search.errorState} isAdmin={isAdmin} onRetry={onRetry} /> : null}
        {search.result ? <KnowledgeSearchResultsHead id={id} query={search.query} total={evidence.length}
          kept={leadingHits.length + trailingHits.length} scope={scope} timings={search.result.timings_ms}
          filters={{ ref: filterToggle, offered: offered.any, open: filtersOpen, active: activeFacetCount(facets),
            onToggle: () => setFiltersOpen(!filtersOpen) }} /> : null}
      </div>
      {search.result ? <>
        {evidence.length === 0 ? <>
          <p className="knowledge-search__empty">{noMatchText(locale)}</p>
          {scope?.products.length && onResetScope ? <button type="button" className="admin-panel__action-btn"
            data-testid="search-reset-scope" onClick={onResetScope}>
            {text(locale, "Reset filters and search all products", "Filter zurücksetzen und alle Produkte durchsuchen")}</button> : null}
        </> : <>
          {filtersOpen && offered.any ? <KnowledgeSearchFilters id={`${id}-filters`} offered={offered} facets={facets} onChange={setFacets} /> : null}
          <KnowledgeActiveFilters facets={facets} onChange={dropFilter} />
          <ResultsList id={id} workspaceId={workspaceId} query={search.query} evidence={evidence} leading={leading} trailing={trailing}
            selected={selected} choose={setSelected} />
        </>}
        {evidence.length ? <KnowledgeRelatedEntities key={JSON.stringify([search.query, lookup])} workspaceId={workspaceId}
          query={search.query} lookup={lookup} /> : null}
        <SearchAvailability states={search.result.mode_states} />
      </> : null}
    </div>
  );
}

// The answer and the hit lists (the low-relevance tail apart), and the chosen hit's preview.
function ResultsList({ id, workspaceId, query, evidence, leading, trailing, selected, choose }: {
  id: string; workspaceId: string; query: string; evidence: EvidenceHit[]; leading: PresentedHits; trailing: PresentedHits;
  selected: EvidenceHit | null; choose: (hit: EvidenceHit | null) => void;
}) {
  const locale = useLocale();
  // The answer rests on the top hits of the whole answer, not on what the filters currently show, one per page
  // (and page family) first; it is asked as soon as the search result is in. KnowledgeAnswer compares the keys by value.
  const answerKeys = answerEvidenceKeys(presentedEvidence(presentHits(evidence)));
  const numberOf = hitNumbers([...leading, ...trailing]);
  const hitOf = new Map(evidence.map((hit) => [hit.evidence_key, hit] as const));
  const terms = queryTerms(query);
  const openCited = (key: string) => {
    const hit = hitOf.get(key);
    if (hit) choose(hit);
  };
  const askInChat = () => {
    const visible = [...leading, ...trailing].map((entry) => entry.hit);
    const href = prepareAskInChat(workspaceId, query, visible, browserStore(), locale);
    if (typeof window !== "undefined") window.location.assign(href);
  };
  return (
    <>
      <div className="knowledge-search__results" aria-labelledby={`${id}-title`}>
        <KnowledgeAnswer workspaceId={workspaceId} query={query} evidenceKeys={answerKeys}
          numberOf={numberOf} hitOf={hitOf} onOpen={openCited} onAskInChat={askInChat} />
        {leading.length + trailing.length === 0 ? <p className="knowledge-search__empty">
          {text(locale, "No passage matches these filters.", "Keine Textstelle passt zu diesen Filtern.")}</p> : null}
        {leading.length ? (
          <KnowledgeHitGroups shown={leading} workspaceId={workspaceId} selectedKey={selected?.evidence_key ?? null}
            onSelect={choose} labelledBy={`${id}-title`} terms={terms} />
        ) : null}
        {trailing.length ? (
          <section aria-labelledby={`${id}-tail`} data-testid="search-less-relevant">
            <h3 id={`${id}-tail`} className="knowledge-search__tail-head">{text(locale, "Less relevant", "Weniger relevant")}</h3>
            <KnowledgeHitGroups shown={trailing} workspaceId={workspaceId} terms={terms}
              selectedKey={selected?.evidence_key ?? null} onSelect={choose} labelledBy={`${id}-tail`} />
          </section>
        ) : null}
      </div>
      {selected ? (
        <KnowledgeHitPreview workspaceId={workspaceId} hit={selected} terms={terms} onClose={() => choose(null)} />
      ) : null}
    </>
  );
}
