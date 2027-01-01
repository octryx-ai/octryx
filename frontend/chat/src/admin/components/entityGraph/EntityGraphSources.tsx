import { formatLocaleNumber, text, useLocale } from "../../../i18n/index";
import type { EntityGraphState } from "./useEntityGraphPanelState";
import { sourceCount } from "./kgView";

export function SourceViewSwitch({ hits, activeQuery, map, onChange }: {
  hits: number; activeQuery: string; map: boolean; onChange: (map: boolean) => void;
}) {
  const locale = useLocale();
  const term = activeQuery.trim();
  const what = map ? sourceCount(hits, locale) : text(locale, "Sources", "Quellen");
  const views: Array<[boolean, string]> = [[true, text(locale, "Source map", "Quellenkarte")], [false, text(locale, "Network", "Netzwerk")]];
  return <>
    <div className="sm-top">
      <strong>{text(locale, `${what} mentioning “${term}”`, `${what} mit „${term}“`)}</strong>
      <div role="group" aria-label={text(locale, "Result view", "Ergebnisansicht")}>
        {views.map(([value, label]) => <button type="button" key={String(value)} aria-pressed={map === value}
          onClick={() => onChange(value)}>{label}</button>)}</div>
    </div>
    <p className="sm-scope">{map
      ? text(locale, "Each result shows the first text match in the current revision.",
        "Jedes Ergebnis zeigt den ersten Texttreffer in der aktuellen Revision.")
      : text(locale, "Text matches are shown separately from entity relationships.",
        "Texttreffer werden getrennt von den Beziehungen zwischen Entitäten gezeigt.")}</p>
  </>;
}

/** Pages through the sources of a search when this view loaded only some of them. */
export function SourcePages({ g, canMap }: { g: EntityGraphState; canMap: boolean }) {
  const locale = useLocale();
  const { payload, loading, maxNodes, sourcePage, setSourcePage } = g;
  const total = payload?.stats?.matching_sources ?? 0;
  const loaded = payload?.nodes.filter((node) => node.node_type === "Source").length ?? 0;
  if (!sourcePage && (canMap || total <= loaded)) return null;
  const shown = formatLocaleNumber(locale, total);
  return <nav className="kg-pages" aria-label={text(locale, "Source pages", "Quellenseiten")}>
    {sourcePage > 0 ? <>
      <button type="button" className="admin-panel__action-btn" onClick={() => setSourcePage(0)}>{text(locale, "All relationships", "Alle Beziehungen")}</button>
      <button type="button" className="admin-panel__action-btn" disabled={loading || sourcePage === 1}
        onClick={() => setSourcePage(sourcePage - 1)}>{text(locale, "Previous sources", "Vorherige Quellen")}</button>
      <span role="status">{` ${text(locale, "Page", "Seite")} ${sourcePage} `}</span>
      <button type="button" className="admin-panel__action-btn" disabled={loading || sourcePage * (maxNodes - 1) >= total}
        onClick={() => setSourcePage(sourcePage + 1)}>{text(locale, "Next sources", "Nächste Quellen")}</button>
    </> : <button type="button" className="admin-panel__action-btn" onClick={() => setSourcePage(1)}>
      {text(locale, `Browse all ${shown} sources`, `Alle ${shown} Quellen ansehen`)}</button>}
  </nav>;
}
