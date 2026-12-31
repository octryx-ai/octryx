import { text, useLocale } from "../../i18n/index";
import { useEffect, useId, useRef, useState } from "react";
import { workspaceKnowledgeApi } from "../../features/workspaceKnowledge/workspaceKnowledgeApi";
import type { KnowledgeSource, SourceDetail } from "../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { KnowledgeSourceUploadPanel } from "./KnowledgeSourceUploadPanel";
import { KnowledgeDocumentPanel } from "./document/KnowledgeDocumentPanel";
import { documentHref, requestedDocument } from "./document/documentViewModel";
import { DataTable } from "../../layout/DataTable";
import { ActionMenu } from "../../features/workflowSurfaces/ActionMenu";
import { takeDocumentUploadRequest } from "../../features/knowledge/knowledgeEntryIntent";
import { INITIAL_SOURCE_LIMIT, removedNotice, sourceListingSummary, sourceRow } from "./sourceInventoryModel";
import { useSourcePages } from "./useSourcePages";
import { documentOriginLine, originOptions, syncedOriginOf } from "./syncedSourceModel";
import { IndexingSummary, OriginFilter, StageLabel, UploadNotice } from "./KnowledgeIngestionStatus";
import { useUploadProgress } from "./useUploadProgress";
import type { UploadProgress } from "./uploadProgress";
import "./knowledge-contribution.css";

// The source page of a synced document opens in a new tab, only from the explicit "Open in …".
function openExternal(url: string) {
  if (!/^https?:\/\//i.test(url) || typeof window === "undefined") return;
  window.open(url, "_blank", "noopener,noreferrer");
}

const currentSearch = () => (typeof window === "undefined" ? "" : window.location.search);

// The open document lives in the address (?document=<id>, &document_view=page), so a link opens it again.
function writeDocumentParam(sourceId: string | null) {
  if (typeof window === "undefined" || !window.history?.replaceState) return;
  try {
    window.history.replaceState(window.history.state, "", `${window.location.pathname}${documentHref(window.location.search, sourceId)}`);
  } catch {
    // An address that cannot be rewritten only loses the deep link.
  }
}

function message(failure: unknown): string {
  return failure instanceof Error ? failure.message : String(failure);
}

function useInventoryState(workspaceId: string) {
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<KnowledgeSource | null>(null);
  const [requested] = useState(() => requestedDocument(currentSearch()));
  const [detail, setDetail] = useState<SourceDetail | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  // "Upload document" on the Search entry opens this page with its upload drawer (authors only).
  const [adding, setAdding] = useState(() => takeDocumentUploadRequest(workspaceId));
  const [refresh, setRefresh] = useState(0);
  const [notice, setNotice] = useState<string | null>(null);
  const [enabling, setEnabling] = useState(false);
  const [enableError, setEnableError] = useState<string | null>(null);
  const pages = useSourcePages(workspaceId, query, refresh, workspaceKnowledgeApi.sourcePage, INITIAL_SOURCE_LIMIT);
  return { query, setQuery, selected, setSelected, requested, detail, setDetail, detailError, setDetailError, filter, setFilter,
    adding, setAdding, setRefresh, notice, setNotice, enabling, setEnabling, enableError, setEnableError, ...pages };
}

type InventoryState = ReturnType<typeof useInventoryState>;

function useDocumentDrawer(workspaceId: string, inventory: InventoryState) {
  const { requested, loaded, setSelected, setDetail, setDetailError, setNotice, setRefresh, setEnabling, setEnableError } = inventory;
  const request = useRef(0);
  const selectedId = useRef<string | null>(null);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, [workspaceId]);
  const reload = () => { setNotice(null); setRefresh((value) => value + 1); };
  const inspect = async (source: KnowledgeSource, keepAddress = false) => {
    const generation = ++request.current;
    selectedId.current = source.source_id;
    setSelected(source); setDetail(null); setDetailError(null); setNotice(null);
    if (!keepAddress) writeDocumentParam(source.source_id);
    try {
      const result = await workspaceKnowledgeApi.sourceDetail(workspaceId, source.source_id);
      if (alive.current && request.current === generation) setDetail(result);
    } catch (failure) {
      if (alive.current && request.current === generation) setDetailError(message(failure));
    }
  };
  const close = () => {
    request.current++; selectedId.current = null;
    setSelected(null); setDetail(null); setDetailError(null);
    writeDocumentParam(null);
  };
  // A link to one document (?document=<id>) opens it once; the listing carries its title, else the id stands in.
  const opened = useRef(false);
  useEffect(() => {
    if (opened.current || !requested.sourceId) return;
    opened.current = true;
    const known = loaded.find((source) => source.source_id === requested.sourceId);
    void inspect(known ?? ({ source_id: requested.sourceId, display_title: requested.sourceId } as KnowledgeSource), true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [requested.sourceId]);
  // The removed document's drawer closes (only if it is still the open one) and the list reloads.
  const removed = (source: KnowledgeSource) => {
    if (selectedId.current === source.source_id) close();
    setRefresh((value) => value + 1);
    setNotice(sourceRow(source).title);
  };
  // The server decides who may enable it.
  const enable = async () => {
    setEnabling(true); setEnableError(null);
    try {
      await workspaceKnowledgeApi.enable(workspaceId);
      if (alive.current) reload();
    } catch (failure) {
      if (alive.current) setEnableError(message(failure));
    } finally {
      if (alive.current) setEnabling(false);
    }
  };
  return { reload, inspect, close, removed, enable };
}

type OriginChoice = { options: string[]; value: string; onChange: (value: string) => void };

function SourcesToolbar({ id, inventory, origin, mayAuthor, reload }: {
  id: string; inventory: InventoryState; origin: OriginChoice; mayAuthor: boolean; reload: () => void;
}) {
  const locale = useLocale();
  const { filter, setFilter, setQuery, setNotice, listing, loaded, hasMore, query, adding, setAdding } = inventory;
  return (
    <div className="knowledge-sources__toolbar">
      <form className="knowledge-sources__filter" role="search"
        onSubmit={(event) => { event.preventDefault(); setNotice(null); setQuery(filter.trim()); }}>
        <label htmlFor={`${id}-filter`} className="knowledge-sources__sr-only">{text(locale, "Find by title or key", "Nach Titel oder Schlüssel suchen")}</label>
        <input id={`${id}-filter`} type="search" className="admin-panel__input" value={filter} maxLength={200}
          placeholder={text(locale, "Find by title or key", "Nach Titel oder Schlüssel suchen")}
          onChange={(event) => { setFilter(event.target.value); if (!event.target.value) setQuery(""); }} />
        <button type="submit" className="admin-panel__action-btn">{text(locale, "Find", "Suchen")}</button>
      </form>
      <OriginFilter {...origin} />
      {/* An empty Workspace is said once, by the list's empty state. */}
      {listing && (loaded.length || query) ? <p className="admin-panel__note knowledge-sources__summary" role="status">
        {sourceListingSummary(loaded.length, hasMore, query, locale)}</p> : null}
      <div className="knowledge-sources__actions">
        <button type="button" className="admin-panel__action-btn" onClick={reload}>{text(locale, "Refresh", "Aktualisieren")}</button>
        {mayAuthor ? <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary"
          aria-haspopup="dialog" aria-expanded={adding} onClick={() => setAdding(true)}>{text(locale, "Add document", "Dokument hinzufügen")}</button> : null}
      </div>
    </div>
  );
}

function SourcesProblem({ inventory, enable, mayAuthor }: { inventory: InventoryState; mayAuthor: boolean; enable: () => Promise<void> }) {
  const locale = useLocale();
  const { error, listing, enabling, enableError } = inventory;
  return <div className="knowledge-sources__problem">
    <p role="alert">{error}</p>
    {!listing && mayAuthor ? <button type="button" className="admin-panel__action-btn" disabled={enabling}
      onClick={() => void enable()}>{enabling ? text(locale, "Enabling…", "Wird aktiviert…") : text(locale, "Enable Knowledge for this workspace", "Wissen für diesen Workspace aktivieren")}</button> : null}
    {enableError ? <p role="alert">{enableError}</p> : null}
  </div>;
}

type SourceRows = { source: KnowledgeSource; row: ReturnType<typeof sourceRow>; synced: ReturnType<typeof syncedOriginOf> }[];

function SourcesTable({ rows, inventory, progress, inspect }: {
  rows: SourceRows; inventory: InventoryState; progress: UploadProgress | null;
  inspect: (source: KnowledgeSource) => Promise<void>;
}) {
  const locale = useLocale();
  const { selected, query } = inventory;
  return <div className="knowledge-sources__list"><DataTable<SourceRows[number]> label={text(locale, "Documents", "Dokumente")} testId="knowledge-documents"
    rows={rows} rowKey={({ row }) => row.id} selectedKey={selected?.source_id ?? (rows.some(({ row }) => row.id === progress?.sourceId) ? progress?.sourceId : null)}
    onOpen={({ source }) => void inspect(source)}
    empty={{ text: query ? text(locale, "No document matches this filter.", "Kein Dokument passt zu diesem Filter.") : text(locale, "No documents yet.", "Noch keine Dokumente.") }}
    columns={[
      { key: "title", header: text(locale, "Title", "Titel"), grow: true, render: ({ source, row, synced }) => <span className="knowledge-sources__title-cell">
        {/* A synced item links to its page at the source and says when it was removed there. */}
        {/* The title opens the document here; the source page only through "Open in …". */}
        <strong className="knowledge-sources__title">{row.title}</strong>
        {synced?.removedAtSource ? <span className="admin-panel__badge admin-panel__badge--inactive"
          data-testid="source-removed-at-source">{text(locale, "Removed at source", "An der Quelle entfernt")}</span> : null}
        {progress?.sourceId === row.id ? <span><StageLabel stage={progress.stage} /></span> : null}
        {/* Where it comes from, not its internal key; the key stays as tooltip and in the filter. */}
        <span className="knowledge-sources__key" title={row.key || undefined}>{text(locale, documentOriginLine(source), synced ? `Aus ${synced.sourceName}` : "Hochgeladen")}</span>
      </span> },
      { key: "revisions", header: text(locale, "Revisions", "Revisionen"), nowrap: true,
        render: ({ row }) => <span data-label={text(locale, "Revisions", "Revisionen")}>{row.revisions}</span> },
    ]}
    rowMenu={rows.some(({ synced }) => synced?.url) ? ({ row, synced }) => synced?.url ? <ActionMenu row={{ objectName: row.title }} items={[
      { label: text(locale, `Open in ${synced.sourceName}`, `In ${synced.sourceName} öffnen`), onSelect: () => openExternal(synced.url as string) },
    ]} /> : null : undefined} /></div>;
}

export function KnowledgeSourceInventory({ workspaceId, mayAuthor }: { workspaceId: string; mayAuthor: boolean }) {
  const locale = useLocale();
  const id = useId();
  const inventory = useInventoryState(workspaceId);
  const { reload, inspect, close, removed, enable } = useDocumentDrawer(workspaceId, inventory);
  const { selected, requested, detail, detailError, adding, setAdding, setRefresh, notice, listing, loaded, error } = inventory;
  const { loadingMore, loadMore, hasMore } = inventory;
  const { progress, track, checkAgain, dismiss } = useUploadProgress(workspaceId);
  const [originChoice, setOriginChoice] = useState("");
  const options = originOptions(loaded);
  const originValue = options.includes(originChoice) ? originChoice : "";
  const rows = loaded.filter((source) => !originValue || documentOriginLine(source) === originValue)
    .map((source) => ({ source, row: sourceRow(source, locale), synced: syncedOriginOf(source) }));
  const openUploaded = (upload: UploadProgress) => void inspect(loaded.find((source) => source.source_id === upload.sourceId)
    ?? ({ source_id: upload.sourceId, display_title: upload.title } as KnowledgeSource));
  const panel = selected ? <KnowledgeDocumentPanel workspaceId={workspaceId} sourceId={selected.source_id}
    title={sourceRow(selected, locale).title} detail={detail} error={detailError} mayAuthor={mayAuthor}
    mode={requested.page && requested.sourceId === selected.source_id ? "page" : "panel"}
    pageHref={documentHref(currentSearch(), selected.source_id, true)} backHref={documentHref(currentSearch(), null)}
    onRemoved={() => { if (progress?.sourceId === selected.source_id) dismiss(); removed(selected); }} onClose={close} /> : null;
  // "Open as page": the same document full width, without the list.
  if (selected && requested.page && requested.sourceId === selected.source_id) {
    return <section className="knowledge-contribution" aria-label={text(locale, "Document", "Dokument")}>{panel}</section>;
  }
  return <section className="knowledge-contribution" aria-label={text(locale, "Available knowledge sources", "Verfügbare Wissensquellen")}>
    {/* One title only: the page header says "Documents" and its purpose. One filter row: find on the
        left, the page's actions at its end, as on the other list pages (UI set). */}
    <SourcesToolbar id={id} inventory={inventory} mayAuthor={mayAuthor} reload={reload}
      origin={{ options, value: originValue, onChange: setOriginChoice }} />
    {adding && mayAuthor ? <KnowledgeSourceUploadPanel workspaceId={workspaceId} progress={progress} onClose={() => setAdding(false)}
      onUploaded={(result, title) => { track(result, title); setRefresh((value) => value + 1); }} /> : null}
    {progress && !adding ? <UploadNotice progress={progress} onOpen={() => openUploaded(progress)} onCheck={checkAgain} onDismiss={dismiss} /> : null}
    {listing ? <IndexingSummary listing={listing} /> : null}
    {notice ? <p className="admin-panel__note" role="status">{text(locale, removedNotice(notice), `„${notice}“ wurde aus der Suche dieses Workspaces entfernt.`)}</p> : null}
    {error ? <SourcesProblem inventory={inventory} enable={enable} mayAuthor={mayAuthor} /> : null}
    {!listing && !error ? <p role="status">{text(locale, "Loading documents…", "Dokumente werden geladen…")}</p> : null}
    {listing ? <SourcesTable rows={rows} inventory={inventory} progress={progress} inspect={inspect} /> : null}
    {hasMore ? <button type="button" className="admin-panel__action-btn knowledge-sources__more" disabled={loadingMore}
      onClick={() => void loadMore()}>{loadingMore ? text(locale, "Loading…", "Wird geladen…") : text(locale, "Load more documents", "Weitere Dokumente laden")}</button> : null}
    {panel}
  </section>;
}
