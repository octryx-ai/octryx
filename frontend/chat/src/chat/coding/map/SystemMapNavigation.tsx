// Where the system map stands, and the ways to another place: the path above it, its pages and the search.
import { formatLocaleNumber, text, useLocale, type Locale } from "../../../i18n/index";
import { SearchIcon } from "../../ChatShellIcons";
import { PlaceName } from "./RepositoryName";
import { Paged, Pager, PlaceButton } from "./SystemMapDetails";
import { ImpactMarks } from "./SystemMapMarkers";
import type { Marks } from "./systemMapImpact";
import { lineage, type Place, type SystemModel } from "./systemMapModel";
import { PAGE_SIZE } from "./systemMapScene";
import { filesWord, placeName } from "./systemMapWords";
import type { SystemMapSearch, SystemMapView } from "./useSystemMapView";

const searchWord = (locale: Locale) => text(locale, "Find a repository, folder or file", "Repository, Ordner oder Datei finden");

function Ancestors({ scope, onOpen }: { scope: Place; onOpen: (place: Place) => void }) {
  const locale = useLocale();
  const ancestors = lineage(scope).slice(1).reverse();
  if (!ancestors.length) return null;
  return (
    <nav aria-label={text(locale, "Position in the map", "Position in der Karte")}>
      <ol>{ancestors.map((item) => (
        <li key={item.id}><button type="button" className="system-map__crumb" onClick={() => onOpen(item)}><PlaceName place={item} /></button></li>
      ))}</ol>
    </nav>
  );
}

export function MapPosition({ view, page, marks, search, searchId, isRoot, onOpen }: {
  view: SystemMapView; page: number; marks?: Marks; search: SystemMapSearch; searchId: string; isRoot: boolean;
  onOpen: (place: Place) => void;
}) {
  const locale = useLocale();
  const { scope } = view;
  const searchLabel = searchWord(locale);
  return (
    <div className="system-map__where">
      <Ancestors scope={scope} onOpen={onOpen} />
      <h2 ref={view.heading} tabIndex={-1}>{placeName(locale, scope)}</h2>
      <span className="system-map__muted">{filesWord(locale, scope.files)}</span>
      {isRoot ? null : <ImpactMarks marks={marks} />}
      <div className="system-map__tools">
        <Pager total={scope.children.length} size={PAGE_SIZE} page={page} onPage={view.turn}
          label={text(locale, "Map pages, most connected first", "Kartenseiten, am stärksten verbundene zuerst")} />
        <button ref={search.toggle} type="button" className="system-map__button system-map__find" aria-label={searchLabel} title={searchLabel}
          aria-expanded={search.searching} aria-controls={`${searchId}-panel`}
          onClick={search.onToggle}><SearchIcon /></button>
      </div>
    </div>
  );
}

export function MapSearch({ search, searchId, model, onOpen }: {
  search: SystemMapSearch; searchId: string; model: SystemModel; onOpen: (place: Place) => void;
}) {
  const locale = useLocale();
  const { query, results } = search;
  return (
    <div id={`${searchId}-panel`} className="system-map__search" role="search" hidden={!search.searching} onKeyDown={search.onKeyDown}>
      <label htmlFor={searchId}>{searchWord(locale)}</label>
      <input ref={search.field} id={searchId} type="search" className="system-map__input" value={query} autoComplete="off"
        onChange={(event) => search.setQuery(event.target.value)} />
      {query.trim() ? (
        <div className="system-map__results">
          <p role="status">{results.length
            ? text(locale, `${formatLocaleNumber(locale, results.length)} found`, `${formatLocaleNumber(locale, results.length)} gefunden`)
            : text(locale, "Nothing found. Try part of a name or path.", "Nichts gefunden. Versuchen Sie einen Teil des Namens oder Pfads.")}</p>
          <Paged key={query} items={results} label={text(locale, "Search results", "Suchergebnisse")}>
            {(result) => <PlaceButton place={result} model={model} onOpen={onOpen} />}
          </Paged>
        </div>
      ) : null}
    </div>
  );
}
