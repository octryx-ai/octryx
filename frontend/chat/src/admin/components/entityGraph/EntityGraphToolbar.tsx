// The graph's top bar: the count line ("128 entities · 212 relationships"), a bounded-view note with the
// ways to narrow down, the entity list switch and "Advanced" (window size, graph layers, structure nodes, how to
// read). The search field only shows where no page filter bar searches (outside Knowledge › Explore).

import type { ReactNode } from "react";
import { text, useLocale } from "../../../i18n/index";

const MAX_NODE_OPTIONS = [50, 100, 150];

type Props = {
  query: string;
  onQueryChange: (value: string) => void;
  onSearch: () => void;
  canReset: boolean;
  onReset: () => void;
  maxNodes: number;
  onMaxNodes: (value: number) => void;
  // Structure nodes and literal values (entityGraphNoise.ts), hidden by default.
  showNoise?: boolean;
  onShowNoise?: (value: boolean) => void;
  count: string | null;
  // A passing message about the last Expand ("12 new around score-api", "Nothing new around …").
  note?: string;
  truncated: boolean;
  listOpen?: boolean;
  onListOpen?: (open: boolean) => void;
  layers?: ReactNode;
  // Advanced › Relationship kinds (EntityGraphKindFilter), when the view has more than one.
  kinds?: ReactNode;
  trail?: ReactNode;
  // False when the page's own filter bar searches (Knowledge → Explore).
  showSearch?: boolean;
};

const HELP: Array<[string, string]> = [
  ["Click an entity to see its relationships; double-click or Expand loads its neighbourhood.",
    "Klicken Sie auf eine Entität, um ihre Beziehungen zu sehen; Doppelklick oder „Erweitern“ lädt ihre Umgebung."],
  ["The legend filters by type: click hides a type, double-click shows it alone.",
    "Die Legende filtert nach Typ: Klick blendet einen Typ aus, Doppelklick zeigt ihn allein."],
  ["Scroll or + / − to zoom, drag or arrow keys to pan, 0 to fit.",
    "Scrollen oder + / − zoomt, Ziehen oder Pfeiltasten verschieben, 0 passt die Ansicht ein."],
  ["Search matches names and relationship statements; connected entities are shown for context.",
    "Die Suche findet Namen und Beziehungsaussagen; verbundene Entitäten werden als Kontext gezeigt."],
];

function Advanced(props: Props) {
  const locale = useLocale();
  return <details className="kg-advanced">
    <summary className="admin-panel__action-btn kg-bar__btn">{text(locale, "Advanced", "Erweitert")}</summary>
    <div className="kg-advanced__panel">
      <label className="kg-advanced__field">
        <span>{text(locale, "Entities per view", "Entitäten pro Ansicht")}</span>
        <select className="admin-panel__input" value={props.maxNodes}
          onChange={(event) => props.onMaxNodes(Number(event.target.value))}>
          {MAX_NODE_OPTIONS.map((value) => <option key={value} value={value}>{value}</option>)}
        </select>
      </label>
      {props.layers ? <div className="kg-advanced__field"><span>{text(locale, "Graph layers", "Graph-Ebenen")}</span>{props.layers}</div> : null}
      {props.kinds ? <div className="kg-advanced__field"><span>{text(locale, "Relationship kinds", "Beziehungsarten")}</span>{props.kinds}</div> : null}
      {props.onShowNoise ? <label className="admin-panel__checkbox kg-advanced__check">
        <input type="checkbox" checked={Boolean(props.showNoise)}
          onChange={(event) => props.onShowNoise?.(event.target.checked)} />
        {text(locale, "Show documents, chapters and literal values", "Dokumente, Kapitel und einfache Werte zeigen")}
      </label> : null}
      <ul className="kg-advanced__help">
        {HELP.map(([english, german]) => <li key={english}>{text(locale, english, german)}</li>)}
      </ul>
    </div>
  </details>;
}

function GraphSearch({ query, onQueryChange, onSearch, canReset, onReset }: Props) {
  const locale = useLocale();
  return <form className="kg-bar__search" role="search" onSubmit={(event) => { event.preventDefault(); onSearch(); }}>
    <input type="search" className="admin-panel__input" aria-label={text(locale, "Search graph entities", "Entitäten im Graphen suchen")}
      placeholder={text(locale, "Search entity names or relationship statements", "Entitätsnamen oder Beziehungsaussagen suchen")}
      value={query} onChange={(event) => onQueryChange(event.target.value)} />
    <button type="submit" className="admin-panel__action-btn admin-panel__action-btn--primary">{text(locale, "Search", "Suchen")}</button>
    {canReset ? <button type="button" className="admin-panel__action-btn" onClick={onReset}>{text(locale, "Reset", "Zurücksetzen")}</button> : null}
  </form>;
}

export function EntityGraphToolbar(props: Props) {
  const locale = useLocale();
  return <div className="kg-bar">
    {props.showSearch === false ? null : <GraphSearch {...props} />}
    <div className="kg-bar__row">
      <div className="kg-bar__status">
        {props.count ? <p className="kg-bar__count" role="status">{props.count}</p> : null}
        {props.count && props.truncated ? <>
          <span className="kg-bar__bounded">{text(locale, "Partial view", "Teilansicht")}</span>
          <span className="kg-bar__hint">{text(locale, "Refine the search or expand an entity to see more.",
            "Verfeinern Sie die Suche oder erweitern Sie eine Entität, um mehr zu sehen.")}</span>
        </> : null}
        {props.note ? <span className="kg-bar__note" role="status">{props.note}</span> : null}
        {props.trail}
      </div>
      <div className="kg-bar__actions">
        {props.onListOpen ? <button type="button" className="admin-panel__action-btn kg-bar__btn kg-bar__list-toggle" aria-pressed={Boolean(props.listOpen)}
          onClick={() => props.onListOpen?.(!props.listOpen)}>{text(locale, "Entity list", "Entitätenliste")}</button> : null}
        <Advanced {...props} />
      </div>
    </div>
  </div>;
}
