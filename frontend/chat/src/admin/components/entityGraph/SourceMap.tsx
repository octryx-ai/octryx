import { useEffect, useId, useState } from "react";
import { formatLocaleNumber, text, useLocale, type Locale } from "../../../i18n/index";
import { readJson } from "../../../features/format/adminPanelHelpers";
import { EntityGraphCitation } from "./EntityGraphCitation";
import type { GraphEvidence } from "./entityGraphTypes";
import { familyInfo } from "./sourceFamilies";
import type { SourceRequest } from "./sourceMapRequest";
import "./source-map.css";

type Hit = GraphEvidence & { before: string; match: string; after: string };
type Page = { workspace_id: string; groups: Record<string, number>; family: string;
  total: number; page: number; size: number; items: Hit[] };

function Icon({ path = "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0Zm-2 5 6 6" }: { path?: string }) {
  return <svg width="19" height="19" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.8" strokeLinejoin="round" strokeLinecap="round"><path d={path} /></svg>;
}

function Branches({ data, query, locale, choose }: { data: Page; query: string; locale: Locale; choose: (key: string) => void }) {
  const groups = Object.entries(data.groups);
  return <div className="sm-tree">
    <div className="sm-term"><Icon /><strong title={query}>{query}</strong></div>
    <svg className="sm-lines" aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">
      {groups.map(([key], i) => {
        const y = 100 * (i + .5) / groups.length;
        return <path key={key} d={`M0 50 C50 50 50 ${y} 100 ${y}`} fill="none" strokeWidth="2"
          vectorEffect="non-scaling-stroke" stroke={`var(--kg-type-${familyInfo(key).slot})`} />;
      })}
    </svg>
    <div className="sm-groups" role="group" aria-label={text(locale, "Connectors", "Konnektoren")}>
      {groups.map(([key, count]) => {
        const { label, slot, icon } = familyInfo(key, locale);
        return <button type="button" className="admin-panel__action-btn" key={key} aria-pressed={data.family === key} onClick={() => choose(key)}
          style={{ color: `var(--kg-type-${slot})` }}>
          <Icon path={icon} /><strong>{label}</strong><span>{formatLocaleNumber(locale, count)}</span>
        </button>;
      })}
    </div>
  </div>;
}

function SourceRow({ hit, open, projectId, locale, onToggle }: {
  hit: Hit; open: boolean; projectId: string; locale: Locale; onToggle: () => void;
}) {
  const preview = useId();
  const title = hit.source_title || text(locale, "Source", "Quelle");
  const id = title.match(/^([A-Z][A-Z0-9_]*-\d+|[A-Z]+\d{5,})[: ]+(.+)$/);
  return <div className="sm-row">
    <button type="button" className="admin-panel__action-btn" aria-expanded={open} aria-controls={open ? preview : undefined} onClick={onToggle}>
      {id && <span>{id[1]}</span>}<strong>{id?.[2] || title}</strong>
      <Icon path={open ? "m6 9 6 6 6-6" : "m9 6 6 6-6 6"} />
    </button>
    {open && <div className="sm-preview" id={preview}>
      <p>{hit.before}<mark>{hit.match}</mark>{hit.after}</p>
      <EntityGraphCitation evidence={hit} workspaceId={projectId} />
    </div>}
  </div>;
}

function ResultPages({ data, locale, move }: { data: Page; locale: Locale; move: (page: number) => void }) {
  const { page, total, size } = data;
  const last = Math.ceil(total / size);
  const pages = [...new Set([1, page - 1, page, page + 1, last].filter(p => p > 0 && p <= last))];
  const shown = (value: number) => formatLocaleNumber(locale, value);
  const start = (page - 1) * size;
  const expected = Math.min(size, total - start);
  const available = shown(data.items.length);
  const summary = data.items.length === expected
    ? `${shown(start + 1)}–${shown(start + expected)} ${text(locale, "of", "von")} ${shown(total)}`
    : text(locale,
      `${available} of ${shown(expected)} ${expected === 1 ? "match" : "matches"} available on this page · ${shown(total)} total`,
      `${available} von ${shown(expected)} ${expected === 1 ? "Treffer" : "Treffern"} auf dieser Seite verfügbar · ${shown(total)} insgesamt`);
  return <nav aria-label={text(locale, "Source results pages", "Seiten der Quellenergebnisse")}>
    <span aria-live="polite">{summary}</span>
    <button type="button" className="admin-panel__action-btn" aria-label={text(locale, "Previous page", "Vorherige Seite")} disabled={page === 1}
      onClick={() => move(page - 1)}>‹</button>
    {pages.map((p, i) => <span key={p}>{p > pages[i - 1] + 1 && " … "}
      <button type="button" className="admin-panel__action-btn" aria-label={text(locale, `Page ${p}`, `Seite ${p}`)}
        aria-current={page === p ? "page" : undefined} onClick={() => move(p)}>{p}</button></span>)}
    <button type="button" className="admin-panel__action-btn" aria-label={text(locale, "Next page", "Nächste Seite")} disabled={page >= last}
      onClick={() => move(page + 1)}>›</button>
  </nav>;
}

function Results({ data, projectId, locale, move, clear }: {
  data: Page; projectId: string; locale: Locale; move: (page: number) => void; clear: () => void;
}) {
  const [open, setOpen] = useState(0);
  if (!data.total) return <p role="status">{text(locale, "No matching titles.", "Keine passenden Titel.")}{" "}
    <button type="button" className="admin-panel__action-btn" onClick={clear}>{text(locale, "Clear filter", "Filter löschen")}</button></p>;
  return <>
    {data.items.map((hit, i) => <SourceRow key={hit.revision_id} hit={hit} open={open === i} projectId={projectId} locale={locale}
      onToggle={() => setOpen(open === i ? -1 : i)} />)}
    <ResultPages data={data} locale={locale} move={move} />
  </>;
}

function useSourcePage(projectId: string, query: string, request: SourceRequest) {
  const [result, setResult] = useState<{ request: SourceRequest; data: Page | null }>();
  const { family, title, page } = request;
  useEffect(() => {
    let current = true;
    const params = new URLSearchParams({ query, family, title, page: String(page) });
    const load = () => void readJson<Page>(`/api/v1/workspaces/${encodeURIComponent(projectId)}/knowledge/graph/source-map?${params}`)
      .then(data => {
        if (data.workspace_id !== projectId) throw new Error("Workspace mismatch");
        if (current) setResult({ request, data });
      }).catch(() => { if (current) setResult({ request, data: null }); });
    const timer = title && page === 1 ? window.setTimeout(load, 240) : undefined;
    if (timer === undefined) load();
    return () => { current = false; window.clearTimeout(timer); };
  }, [projectId, query, family, title, page, request]);
  return { data: result?.data, busy: result?.request !== request };
}

export function SourceMap({ projectId, query, request, setRequest }: {
  projectId: string; query: string; request: SourceRequest; setRequest: (next: SourceRequest) => void;
}) {
  const locale = useLocale();
  const { data, busy } = useSourcePage(projectId, query, request);
  if (!busy && !data) return <p role="alert">{text(locale, "Could not load sources.", "Die Quellen konnten nicht geladen werden.")}{" "}
    <button type="button" className="admin-panel__action-btn" onClick={() => setRequest({ ...request })}>{text(locale, "Retry", "Erneut versuchen")}</button></p>;
  if (!data) return <p role="status">{text(locale, "Grouping matching sources…", "Passende Quellen werden gruppiert…")}</p>;
  if (!data.family) return <p role="status">{text(locale, "No readable sources still match this search.",
    "Keine lesbare Quelle passt mehr zu dieser Suche.")}</p>;
  const { label, slot, icon } = familyInfo(data.family, locale);
  const filterBy = (title: string) => setRequest({ family: data.family, title, page: 1 });
  return <section className="sm-body" aria-label={text(locale, "Sources by connector", "Quellen nach Konnektor")}>
    {Object.keys(data.groups).length > 1 &&
      <Branches data={data} query={query} locale={locale} choose={key => setRequest({ family: key, title: "", page: 1 })} />}
    <div className="sm-results">
      <div className="sm-heading"><span style={{ color: `var(--kg-type-${slot})` }}><Icon path={icon} /></span>
        <strong>{label}</strong></div>
      <label><Icon /><input type="search" className="admin-panel__input" aria-label={text(locale, "Filter by title", "Nach Titel filtern")}
        placeholder={text(locale, `Filter ${label} by title or key…`, `${label} nach Titel oder Schlüssel filtern…`)}
        maxLength={300} value={request.title} onChange={e => filterBy(e.target.value)} /></label>
      {busy ? <p role="status">{text(locale, "Updating results…", "Ergebnisse werden aktualisiert…")}</p> :
        <Results key={JSON.stringify(request)} data={data} projectId={projectId} locale={locale} clear={() => filterBy("")}
          move={page => setRequest({ family: data.family, title: request.title, page })} />}
    </div>
  </section>;
}
