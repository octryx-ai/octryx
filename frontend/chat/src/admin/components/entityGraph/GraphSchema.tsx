import { useEffect, useRef, useState } from "react";
import { formatLocaleNumber, text, useLocale, type Locale } from "../../../i18n/index";
import { readJson } from "../../../features/format/adminPanelHelpers";
import { FRESH_VIEW, modeLabel, type Mode, type Schema, type SchemaView, type ViewProps } from "./graphSchemaModel";
import { OntologyView } from "./GraphSchemaOntology";
import { TaxonomyView } from "./GraphSchemaTaxonomy";
import "./graph-schema.css";

const MODES: Mode[] = ["Taxonomy", "Ontology"];
const focusSwitch = (bar: HTMLElement | null) => bar?.querySelector<HTMLElement>('[aria-expanded="true"]')?.focus();

function ModeHelp({ mode, locale }: { mode: Mode; locale: Locale }) {
  return <p className="kg-schema__help">{mode === "Taxonomy"
    ? text(locale, "Taxonomy shows how sources, categories and entity classes are sorted.",
      "Die Taxonomie zeigt, wie Quellen, Kategorien und Entitätsklassen geordnet sind.")
    : text(locale, "Ontology shows which classes are linked, by which relationship, each with a cited example where there is one.",
      "Die Ontologie zeigt, welche Klassen durch welche Beziehung verbunden sind, wo vorhanden mit belegtem Beispiel.")}</p>;
}

function SearchSummary({ data, query, locale }: { data: Schema; query: string; locale: Locale }) {
  const number = (value: number) => formatLocaleNumber(locale, value);
  const records = data.term_evidence;
  const neighbours = number(data.node_count - data.match_count);
  return <>
    <strong>{text(locale, `Search · “${query}”`, `Suche · „${query}“`)}</strong>
    <p>{text(locale, `${number(data.source_count)} sources mention this text · ${number(data.match_count)} matching entity labels`
      + ` · ${neighbours} direct neighbours · ${number(data.edge_count)} cited relationships`,
    `${number(data.source_count)} Quellen erwähnen diesen Text · ${number(data.match_count)} passende Entitätsnamen`
      + ` · ${neighbours} direkte Nachbarn · ${number(data.edge_count)} belegte Beziehungen`)}</p>
    {records?.node_count ? <p>{text(locale,
      `${number(records.node_count)} matching records · ${number(records.edge_count)} relationships in these records`,
      `${number(records.node_count)} passende Datensätze · ${number(records.edge_count)} Beziehungen in diesen Datensätzen`)}</p> : null}
    {!records?.node_count && !data.match_count && data.source_count > 0
      && <p>{text(locale, "Only text mentions found.", "Nur Texterwähnungen gefunden.")}</p>}
    {!data.source_count && !data.match_count && <p role="status">{text(locale, "No matching text or structured entities.",
      "Kein passender Text und keine passenden strukturierten Entitäten.")}</p>}
  </>;
}

function SchemaContent({ projectId, query, mode, inspect, view, locale, onView }: Omit<ViewProps, "data"> & {
  projectId: string; query: string; mode: Mode; inspect: (id: string) => void;
}) {
  const [data, setData] = useState<Schema | null>(null);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let current = true;
    const suffix = query ? `?query=${encodeURIComponent(query)}` : "";
    void readJson<Schema>(`/api/v1/workspaces/${encodeURIComponent(projectId)}/knowledge/graph/schema${suffix}`)
      .then(value => {
        if (value.workspace_id !== projectId || (value.query ?? "") !== query) throw new Error("Workspace mismatch");
        if (current) setData(value);
      }).catch(() => { if (current) setError(true); });
    return () => { current = false; };
  }, [projectId, query, attempt]);
  if (error) return <p role="alert">{text(locale, "Could not load the workspace schema.", "Das Workspace-Schema konnte nicht geladen werden.")}{" "}
    <button type="button" className="admin-panel__action-btn" onClick={() => { setError(false); setAttempt(attempt + 1); }}>
      {text(locale, "Retry schema", "Schema erneut laden")}</button></p>;
  if (!data) return <p role="status">{text(locale, "Reading visible sources…", "Sichtbare Quellen werden gelesen…")}</p>;
  return <div className="kg-schema__body" role="region" aria-label={modeLabel(mode, locale)} tabIndex={0}>
    <ModeHelp mode={mode} locale={locale} />
    <p>{text(locale, "All readable sources · Structured layers only. Network filters and extracted relationships are excluded.",
      "Alle lesbaren Quellen · Nur strukturierte Ebenen. Netzwerkfilter und extrahierte Beziehungen sind nicht enthalten.")}</p>
    {query ? <SearchSummary data={data} query={query} locale={locale} /> : null}
    {mode === "Taxonomy" ? <TaxonomyView data={data} view={view} locale={locale} onView={onView} />
      : <OntologyView data={data} view={view} locale={locale} onView={onView} inspect={inspect} />}
  </div>;
}

type Props = {
  projectId: string; query: string; onFocus: (id: string) => void;
  // The graph's focus trail: how deep it is, and going back to one of its steps.
  depth?: number; onReturn?: (index: number) => void;
};

export function GraphSchema({ projectId, query, onFocus, depth = 0, onReturn }: Props) {
  const locale = useLocale();
  const [mode, setMode] = useState<Mode | null>(null);
  const [views, setViews] = useState<Record<string, SchemaView>>({});
  const [left, setLeft] = useState<{ mode: Mode; depth: number } | null>(null);
  const bar = useRef<HTMLDivElement | null>(null);
  const refocus = useRef(false);
  const key = JSON.stringify([projectId, query]);
  useEffect(() => { if (left && depth <= left.depth) setLeft(null); }, [left, depth]);
  useEffect(() => {
    if (!mode || !refocus.current) return;
    refocus.current = false;
    focusSwitch(bar.current);
  }, [mode, left]);
  const inspect = (id: string) => {
    focusSwitch(bar.current);
    onFocus(id);
    if (mode) setLeft({ mode, depth });
    setMode(null);
  };
  const comeBack = () => {
    if (!left) return;
    refocus.current = true;
    onReturn?.(left.depth);
    setMode(left.mode);
    setLeft(null);
  };
  return <section className="kg-schema" aria-label={text(locale, "Workspace schema", "Workspace-Schema")}>
    <div ref={bar} className="kg-bar__actions">
      {MODES.map(name => <button key={name} type="button"
        aria-expanded={mode === name} onClick={() => setMode(mode === name ? null : name)}>{modeLabel(name, locale)}</button>)}
      {left && onReturn && depth > left.depth ? <button type="button" onClick={comeBack}>
        {text(locale, "Back to schema", "Zurück zum Schema")}</button> : null}
    </div>
    {mode && <SchemaContent key={key} projectId={projectId} query={query} mode={mode} inspect={inspect} view={views[key] ?? FRESH_VIEW}
      locale={locale} onView={next => setViews(previous => ({ ...previous, [key]: { ...(previous[key] ?? FRESH_VIEW), ...next } }))} />}
  </section>;
}
