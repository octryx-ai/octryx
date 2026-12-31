import { text, useLocale } from "../../../i18n/index";
import { SidePanel } from "../../../layout/SidePanel";
import { presentFact } from "../relationshipPresenter";
import { connectsEntity, hasSource, mentionsEntity, type ExploreFact } from "./exploreModel";
import { LabelledCell } from "./RelationshipCells";
import { RelationshipSource } from "./RelationshipSource";

type Props = {
  entity: string;
  facts: ExploreFact[];
  busy?: boolean;
  canShowGraph: boolean;
  // The entity this one was opened from inside the panel.
  previous?: string;
  // "Open as page" (design system); absent when the entity already is the page.
  pageHref?: string;
  mode?: "panel" | "page";
  onSearchFor: (name: string) => void;
  onFindRelationships: (name: string) => void;
  onShowInGraph: () => void;
  onSelectEntity: (name: string) => void;
  onBack: () => void;
  onClose: () => void;
};

const sameName = (left: string, right: string) => left.trim().toLowerCase() === right.trim().toLowerCase();

function RelationshipTable({ label, entity, facts, onSelect }: {
  label: string; entity: string; facts: ExploreFact[]; onSelect: (name: string) => void;
}) {
  const locale = useLocale();
  return <div className="knowledge-explore__scroll" role="region" aria-label={label} tabIndex={0}>
    <table className="ds-table knowledge-explore__entity-table" aria-label={label}>
      <thead><tr>
        <th className="ds-table__th" scope="col">{text(locale, "Relationship", "Beziehung")}</th>
        <th className="ds-table__th knowledge-explore__with" scope="col">{text(locale, "With", "Mit")}</th>
        <th className="ds-table__th is-grow" scope="col">{text(locale, "Source", "Quelle")}</th>
      </tr></thead>
      <tbody>{facts.map((fact, index) => {
        const view = presentFact(fact, locale);
        const incoming = !sameName(view.subject, entity);
        const other = incoming ? view.subject : view.object;
        return <tr key={`${fact.citation}-${index}`} className="ds-table__row">
          <td className="ds-table__td"><LabelledCell label={text(locale, "Relationship", "Beziehung")}>{view.relation}{incoming ? text(locale, " this entity", " diese Entität") : ""}</LabelledCell></td>
          <td className="ds-table__td knowledge-explore__with">{other ? <LabelledCell label={text(locale, "With", "Mit")}>
            <button type="button" className="knowledge-explore__link" onClick={() => onSelect(other)}>{other}</button>
          </LabelledCell> : null}</td>
          <td className="ds-table__td is-grow"><LabelledCell label={text(locale, "Source", "Quelle")}>
            <span className="knowledge-explore__statement">{view.headline}</span>
            <RelationshipSource fact={fact} />
          </LabelledCell></td>
        </tr>;
      })}</tbody>
    </table>
  </div>;
}

function Mentions({ facts }: { facts: ExploreFact[] }) {
  const locale = useLocale();
  return <section>
    <h3 className="knowledge-explore__section">{text(locale, "Text mentions", "Erwähnungen im Text")} ({facts.length})</h3>
    <p className="knowledge-explore__count">{text(locale, "The name appears in these statements. That alone does not prove a relationship.", "Der Name erscheint in diesen Aussagen. Das belegt für sich allein keine Beziehung.")}</p>
    <ul className="knowledge-explore__mentions">{facts.map((fact, index) => <li key={`${fact.citation}-${index}`}>
      <span className="knowledge-explore__statement">{presentFact(fact, locale).headline}</span>
      <RelationshipSource fact={fact} />
    </li>)}</ul>
  </section>;
}

// Explore → List: the selected entity over the dimmed list, or as a page. Evidenced relationships, unsourced ones
// and mere mentions are separate, all from the loaded relationships.
export function ExploreEntityPanel({
  entity, facts, busy = false, canShowGraph, previous, pageHref, mode = "panel", onSearchFor, onFindRelationships, onShowInGraph,
  onSelectEntity, onBack, onClose,
}: Props) {
  const locale = useLocale();
  const own = facts.filter((fact) => connectsEntity(fact, entity));
  const sourced = own.filter(hasSource);
  const unsourced = own.filter((fact) => !hasSource(fact));
  const mentions = facts.filter((fact) => mentionsEntity(fact, entity));
  const sources = new Set(own.map((fact) => fact.source_title).filter(Boolean)).size;
  const subtitle = own.length
    ? locale === "de" ? `${own.length} ${own.length === 1 ? "Beziehung" : "Beziehungen"} · ${sources} ${sources === 1 ? "Quelle" : "Quellen"}`
      : `${own.length} ${own.length === 1 ? "relationship" : "relationships"} · ${sources} ${sources === 1 ? "source" : "sources"}`
    : busy ? text(locale, "Loading relationships…", "Beziehungen werden geladen…") : text(locale, "No relationship of this entity is loaded.", "Keine Beziehung dieser Entität geladen.");
  const footer = <>
    <button type="button" className="admin-panel__action-btn" onClick={() => onFindRelationships(entity)}>{text(locale, "Find its relationships", "Beziehungen suchen")}</button>
    {canShowGraph ? <button type="button" className="admin-panel__action-btn" onClick={onShowInGraph}>{text(locale, "Show in graph", "Im Graph anzeigen")}</button> : null}
    <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary"
      onClick={() => onSearchFor(entity)}>{text(locale, "Search for this", "Danach suchen")}</button>
  </>;
  const headerActions = <>
    {previous ? <button type="button" className="admin-panel__action-btn" onClick={onBack}>{text(locale, `Back to ${previous}`, `Zurück zu ${previous}`)}</button> : null}
    {mode === "page" ? <button type="button" className="admin-panel__action-btn" onClick={onClose}>{text(locale, "Back to the list", "Zurück zur Liste")}</button> : null}
  </>;
  return (
    <SidePanel title={entity} subtitle={subtitle} onClose={onClose} pageHref={pageHref} mode={mode} footer={footer}
      headerActions={headerActions} testId="explore-entity">
      {sourced.length ? <RelationshipTable label={text(locale, `Relationships of ${entity}`, `Beziehungen von ${entity}`)} entity={entity} facts={sourced} onSelect={onSelectEntity} /> : null}
      {unsourced.length ? <section>
        <h3 className="knowledge-explore__section">{text(locale, "Without a source", "Ohne Quelle")} ({unsourced.length})</h3>
        <RelationshipTable label={text(locale, `Relationships of ${entity} without a source`, `Beziehungen von ${entity} ohne Quelle`)} entity={entity} facts={unsourced} onSelect={onSelectEntity} />
      </section> : null}
      {mentions.length ? <Mentions facts={mentions} /> : null}
      {own.length || busy ? null : <p className="ds-empty" role="status">
        {text(locale, "No loaded relationship has this entity at either end.", "Keine geladene Beziehung enthält diese Entität.")}</p>}
    </SidePanel>
  );
}
