import { instanceSchedulerState } from "../../../../features/workspaceKnowledge/connectorFreshness";
import type { EntryOverview } from "../../../../features/knowledge/useKnowledgeEntryOverview";
import { text, useLocale } from "../../../../i18n/index";
import { SearchTime } from "./SearchTime";
import { documentSuggestions, startSources } from "./searchStartModel";
import { originText, sourceStateText } from "./searchText";

const TONE_DOT: Record<string, string> = { active: "ok", warning: "attention", danger: "attention", inactive: "muted" };

// Knowledge › Search before the first search: documents this reader may open, narrowed by title while typing (a click
// searches for one), and the sources search reads, each with its state and last sync. Nothing here changes anything;
// it renders nothing while both are loading or empty.
export function KnowledgeSearchStart({ overview, query = "", onAsk }: {
  overview: EntryOverview; query?: string; onAsk: (query: string) => void;
}) {
  const locale = useLocale();
  const connectors = overview.connectors?.connectors ?? [];
  const schedulingOn = instanceSchedulerState(overview.connectors) !== "off";
  const sources = startSources(connectors, schedulingOn);
  const documents = documentSuggestions(overview.listing?.sources ?? [], query);
  const more = connectors.length - sources.length;
  if (!documents.length && !sources.length) return null;
  return (
    <div className="knowledge-search__start" data-testid="search-start">
      {documents.length ? (
        <section className="knowledge-search__start-part" aria-labelledby="knowledge-search-documents">
          <h2 id="knowledge-search-documents" className="knowledge-search__start-head">
            {query.trim() ? text(locale, "Recent documents with this title", "Neue Dokumente mit diesem Titel")
              : text(locale, "Recently added documents", "Zuletzt hinzugefügte Dokumente")}
          </h2>
          <ul className="knowledge-search__suggestions">
            {documents.map((document) => (
              <li key={document.key}>
                <button type="button" className="knowledge-search__suggestion" data-testid="search-suggestion"
                  aria-label={text(locale, `Search for ${document.title}`, `Nach ${document.title} suchen`)}
                  onClick={() => onAsk(document.query)}>{document.title}</button>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {sources.length ? (
        <section className="knowledge-search__start-part" aria-labelledby="knowledge-search-sources">
          <h2 id="knowledge-search-sources" className="knowledge-search__start-head">
            {text(locale, "Searches these sources", "Durchsucht diese Quellen")}</h2>
          <ul className="knowledge-search__sources" data-testid="search-start-sources">
            {sources.map((source) => (
              <li key={source.key} className="knowledge-search__source" title={source.reason ?? undefined}>
                <span className={`knowledge-search__dot knowledge-search__dot--${TONE_DOT[source.tone] ?? "muted"}`} aria-hidden="true" />
                <span className="knowledge-search__source-name" title={source.name}>{source.name}</span>
                <span className="knowledge-search__source-meta">
                  {originText(locale, source.kind)} · {sourceStateText(locale, source.state)}
                  {source.at !== null && source.state !== "Syncing" ? <> · <SearchTime value={source.at} recent /></> : null}
                </span>
              </li>
            ))}
          </ul>
          {more > 0 ? <p className="knowledge-search__hint">
            {text(locale, `and ${more} more ${more === 1 ? "source" : "sources"}`, `und ${more} weitere ${more === 1 ? "Quelle" : "Quellen"}`)}
          </p> : null}
        </section>
      ) : null}
    </div>
  );
}
