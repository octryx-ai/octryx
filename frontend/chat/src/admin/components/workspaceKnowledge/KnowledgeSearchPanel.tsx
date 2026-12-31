import { useEffect, useId, useRef, useState } from "react";
import { KnowledgeSearchResults } from "./KnowledgeSearchResults";
import { DEFAULT_SEARCH_MODE, type SearchScope } from "../../../features/workspaceKnowledge/knowledgeSearchPresenter";
import { splitProducts } from "../../../features/workspaceKnowledge/workspaceKnowledgeRequest";
import { workspaceKnowledgeApi } from "../../../features/workspaceKnowledge/workspaceKnowledgeApi";
import { useKnowledgeSearch } from "./useKnowledgeSearch";
import { KnowledgeEntryOverview } from "../../../features/knowledge/KnowledgeEntryOverview";
import { hasNoDocuments } from "../../../features/knowledge/knowledgeEntryModel";
import { useKnowledgeEntryOverview, type EntryOverview } from "../../../features/knowledge/useKnowledgeEntryOverview";
import { text, useLocale } from "../../../i18n/index";
import { KnowledgeSearchStart } from "./search/KnowledgeSearchStart";
import { KnowledgeSearchToolbar, type SearchFields } from "./search/KnowledgeSearchToolbar";
import { relevanceText } from "./search/relevanceText";
import "./knowledge-search.css";

// Knowledge → Search starts with the workspace status line (sources and their state, and actions); embedded uses
// show the search alone (`showOverview={false}`).
export function KnowledgeSearchPanel({ workspaceId, showOverview = true, isAdmin = false }: {
  workspaceId: string; showOverview?: boolean; isAdmin?: boolean;
}) {
  return showOverview ? <KnowledgeSearchEntry workspaceId={workspaceId} isAdmin={isAdmin} />
    : <KnowledgeSearchBody workspaceId={workspaceId} isAdmin={isAdmin} />;
}

function KnowledgeSearchEntry({ workspaceId, isAdmin }: { workspaceId: string; isAdmin: boolean }) {
  const overview = useKnowledgeEntryOverview(workspaceId);
  return <>
    <KnowledgeEntryOverview overview={overview} isAdmin={isAdmin} />
    <KnowledgeSearchBody workspaceId={workspaceId} emptyWorkspace={hasNoDocuments(overview.listing)} overview={overview}
      isAdmin={isAdmin} />
  </>;
}

// "Search for this" (Knowledge → Explore) hands a query over in the address (`q`); Search runs it once and removes it.
function takeHandedOverQuery(): string {
  if (typeof window === "undefined" || typeof window.location?.search !== "string") return "";
  const url = new URL(window.location.href);
  const query = (url.searchParams.get("q") ?? "").trim().slice(0, 2000);
  if (query) {
    url.searchParams.delete("q");
    window.history.replaceState(window.history.state, "", url.toString());
  }
  return query;
}

// The reranker's state before any search; null until (or unless) the settings read answers.
function useRerankerSettings(workspaceId: string): unknown {
  const [settings, setSettings] = useState<unknown>(null);
  useEffect(() => {
    let current = true;
    setSettings(null);
    Promise.resolve()
      .then(() => workspaceKnowledgeApi.settings(workspaceId))
      .then((value) => { if (current) setSettings(value); })
      .catch(() => undefined);
    return () => { current = false; };
  }, [workspaceId]);
  return settings;
}

function KnowledgeSearchBody({ workspaceId, emptyWorkspace = false, overview = null, isAdmin = false }: {
  workspaceId: string; emptyWorkspace?: boolean; overview?: EntryOverview | null; isAdmin?: boolean;
}) {
  const locale = useLocale();
  const id = useId();
  const handedOver = useRef<string | null>(null);
  if (handedOver.current === null) handedOver.current = takeHandedOverQuery();
  const [fields, setFields] = useState<SearchFields>({
    query: handedOver.current, mode: DEFAULT_SEARCH_MODE, products: "", version: "", optionsOpen: false,
  });
  const change = (patch: Partial<SearchFields>) => setFields((current) => ({ ...current, ...patch }));
  const [searched, setSearched] = useState<{ text: string; scope: SearchScope } | null>(null);
  const search = useKnowledgeSearch(workspaceId);
  const settings = useRerankerSettings(workspaceId);
  const send = (query: string, within: SearchScope) => {
    if (!query.trim()) return;
    setSearched({ text: query, scope: within });
    void search.submit({
      query_text: query, mode: within.mode, limit: 10, products: within.products.length ? within.products : null, version: within.version,
    });
  };
  useEffect(() => {
    const first = handedOver.current;
    if (!first) return;
    handedOver.current = "";
    send(first, { mode: DEFAULT_SEARCH_MODE, products: [], version: null });
    // Runs once for the hand-off; later searches come from the form.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const chosen = splitProducts(fields.products);
  const scope: SearchScope = {
    mode: fields.mode, products: chosen, version: chosen.length && fields.version.trim() ? fields.version.trim() : null,
  };
  const retry = searched ? () => send(searched.text, searched.scope) : undefined;
  const resetScope = searched ? () => {
    change({ products: "", version: "" });
    send(searched.text, { ...searched.scope, products: [], version: null });
  } : undefined;
  // A suggested document goes into the field (so it can be changed) and is searched at once.
  const ask = (query: string) => {
    change({ query });
    send(query, scope);
  };
  const before = !search.busy && !search.result && !search.error;

  return (
    <section className="knowledge-search" aria-label={text(locale, "Knowledge search", "Wissenssuche")}>
      <KnowledgeSearchToolbar id={id} busy={search.busy} fields={fields} onField={change} scope={scope} searched={searched?.scope ?? null}
        relevance={relevanceText(locale, settings, search.result?.mode_states?.rerank)} emptyWorkspace={emptyWorkspace} isAdmin={isAdmin}
        onSubmit={() => send(fields.query, scope)} />
      {overview && before ? <KnowledgeSearchStart overview={overview} query={fields.query} onAsk={ask} /> : null}
      <KnowledgeSearchResults workspaceId={workspaceId} search={search} isAdmin={isAdmin} scope={searched?.scope ?? null}
        onRetry={retry} onResetScope={resetScope} />
    </section>
  );
}
