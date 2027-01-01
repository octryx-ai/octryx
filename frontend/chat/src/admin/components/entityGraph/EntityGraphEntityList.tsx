import { formatLocaleNumber, text, useLocale } from "../../../i18n/index";
import { MATCH_BASIS_ORDER, matchBasisLabel, type MatchBasis } from "./entityGraphMatches";
import { linkLabel, type RankedEntity } from "./entityGraphReading";

type Props = {
  ranked: RankedEntity[];
  bases: Map<string, MatchBasis>;
  query: string;
  selectedId: string;
  neighborIds: Set<string>;
  // The search term and the sources that contain it: drawn in the graph, but not entities.
  mentionIds?: Set<string>;
  searching: boolean;
  onSelect: (id: string) => void;
};

type ItemProps = Pick<Props, "selectedId" | "neighborIds" | "onSelect"> & { entity: RankedEntity; basis: string; mention: boolean };

function EntityItem({ entity, basis, mention, selectedId, neighborIds, onSelect }: ItemProps) {
  const locale = useLocale();
  const selected = entity.id === selectedId;
  const state = selected ? "selected" : neighborIds.has(entity.id) ? "linked" : selectedId ? "dimmed" : "idle";
  return <li>
    <button type="button" className="entity-graph__entity" data-state={state} data-matched={(entity.matched && !mention) || undefined}
      data-entity-id={entity.id} aria-pressed={selected} onClick={() => onSelect(entity.id)}>
      <span className="entity-graph__entity-name">{entity.name}</span>
      {entity.hint ? <span className="entity-graph__entity-source">{entity.hint}</span> : null}
      {basis ? <span className="entity-graph__entity-basis">{basis}</span> : null}
      <span className="entity-graph__entity-meta">
        {state === "linked" ? text(locale, "Linked to selection · ", "Mit der Auswahl verbunden · ") : ""}
        {mention ? text(locale, "Text match only", "Nur Texttreffer") : linkLabel(entity, locale)}
      </span>
    </button>
  </li>;
}

// The primary reading path of the graph: every shown entity with its full name, ranked by its visible
// relationships. With a search, the matches come first, grouped by why they matched; the rest are
// their neighbours, shown for context.
export function EntityGraphEntityList({ ranked, bases, query, selectedId, neighborIds, mentionIds, searching, onSelect }: Props) {
  const locale = useLocale();
  const head = (label: string, count: number) =>
    <h4 className="entity-graph__entities-head">{`${label} (${formatLocaleNumber(locale, count)})`}</h4>;
  const order = (id: string) => MATCH_BASIS_ORDER.indexOf(bases.get(id) ?? "server");
  const isMention = (entity: RankedEntity) => Boolean(mentionIds?.has(entity.id));
  const entities = ranked.filter((entity) => !isMention(entity));
  const mentions = ranked.filter(isMention);
  const matches = searching ? entities.filter((entity) => entity.matched).sort((a, b) => order(a.id) - order(b.id)) : [];
  const rest = searching ? entities.filter((entity) => !entity.matched) : entities;
  const item = (entity: RankedEntity) => <EntityItem key={entity.id} entity={entity} selectedId={selectedId} mention={isMention(entity)}
    basis={entity.matched && searching && !isMention(entity) ? matchBasisLabel(bases.get(entity.id) ?? "server", query, locale) : ""}
    neighborIds={neighborIds} onSelect={onSelect} />;
  return <section className="entity-graph__entities" aria-label={text(locale, "Entities in this view", "Entitäten in dieser Ansicht")}>
    {matches.length ? <>
      {head(text(locale, "Matches", "Treffer"), matches.length)}
      <ol className="entity-graph__entity-list">{matches.map(item)}</ol>
    </> : null}
    {rest.length ? <>
      {head(matches.length ? text(locale, "Connected entities", "Verbundene Entitäten")
        : text(locale, "Entities by relationships", "Entitäten nach Beziehungen"), rest.length)}
      <ol className="entity-graph__entity-list">{rest.map(item)}</ol>
    </> : null}
    {mentions.length ? <>
      {head(text(locale, "Text matches, not entities", "Texttreffer, keine Entitäten"), mentions.length)}
      <ol className="entity-graph__entity-list">{mentions.map(item)}</ol>
    </> : null}
  </section>;
}
