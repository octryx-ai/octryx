import { useState } from "react";
import { formatLocaleNumber, text, useLocale } from "../../../i18n/index";
import type { EntityGraphEdge, EntityGraphPayload, GraphEvidence } from "./entityGraphTypes";
import { EntityGraphCitation } from "./EntityGraphCitation";
import { EntityGraphFilterField } from "./EntityGraphFilterField";
import { humanizeRelation } from "./entityGraphDetailModel";
import { filterByText } from "./entityGraphFilter";
import { isSelfEdge } from "./entityGraphReading";

type Props = { payload: EntityGraphPayload; onSelect: (id: string) => void };

const ROWS = 50;
const FILTER_FROM = 9;

const isEvidence = (item: GraphEvidence) =>
  Boolean(item.citation || item.source_title || item.source_url || item.revision_id || item.repository);

function Evidence({ edge, workspaceId }: { edge: EntityGraphEdge; workspaceId: string }) {
  const locale = useLocale();
  const cited = edge.citations?.filter(isEvidence) ?? [];
  const evidence = cited.length ? cited : isEvidence(edge) ? [edge] : [];
  if (!evidence.length) return <p className="admin-panel__note">
    {text(locale, "No evidence reported for this relationship.", "Zu dieser Beziehung wurde kein Beleg gemeldet.")}</p>;
  return <>{evidence.map((item, index) => <EntityGraphCitation key={item.evidence_key ?? index} evidence={item} workspaceId={workspaceId} />)}</>;
}

function EntityLink({ id, name, onSelect }: { id: string; name?: string; onSelect: (id: string) => void }) {
  const locale = useLocale();
  return <button type="button" className="entity-graph__link" onClick={() => onSelect(id)}>{name || text(locale, "Entity", "Entität")}</button>;
}

// A relationship with the same entity on both ends is stated as such: the extraction merged both names.
function EdgeRow({ edge, names, workspaceId, onSelect }: {
  edge: EntityGraphEdge; names: Map<string, string>; workspaceId: string; onSelect: (id: string) => void;
}) {
  const locale = useLocale();
  const source = <EntityLink id={edge.source} name={names.get(edge.source)} onSelect={onSelect} />;
  return <tr>
    <td data-label={text(locale, "Entities", "Entitäten")}>{isSelfEdge(edge)
      ? <>{source} <span className="entity-graph__self">
        {text(locale, "refers to itself (same entity on both ends)", "verweist auf sich selbst (gleiche Entität an beiden Enden)")}</span></>
      : <>{source}{" → "}<EntityLink id={edge.target} name={names.get(edge.target)} onSelect={onSelect} /></>}</td>
    <td data-label={text(locale, "Relationship and evidence", "Beziehung und Beleg")}>
      <strong title={edge.edge_type}>{humanizeRelation(edge.edge_type, locale)}</strong>
      {edge.description ? <p>{edge.description}</p> : null}
      <Evidence edge={edge} workspaceId={workspaceId} /></td>
  </tr>;
}

function EdgeTable({ title, edges, payload, onSelect }: Props & { title: string; edges: EntityGraphEdge[] }) {
  const locale = useLocale();
  const [term, setTerm] = useState("");
  const [limit, setLimit] = useState(ROWS);
  const names = new Map(payload.nodes.map((node) => [node.id, node.display_name]));
  const found = filterByText(edges, term, (edge) => [names.get(edge.source), names.get(edge.target), edge.edge_type,
    humanizeRelation(edge.edge_type), edge.description, ...[edge, ...(edge.citations ?? [])].flatMap((item) => [item.citation, item.source_title])]);
  const rows = found.slice(0, limit);
  return <details className="entity-graph__all-relations">
    <summary>{`${title} (${formatLocaleNumber(locale, edges.length)})`}</summary>
    {/* A term outlives a shrinking view, so its field stays as long as it hides rows. */}
    {edges.length >= FILTER_FROM || term ? <EntityGraphFilterField value={term} shown={rows.length} total={edges.length}
      onChange={(next) => { setTerm(next); setLimit(ROWS); }} /> : null}
    {rows.length ? <div className="admin-panel__table-wrap"><table className="admin-panel__table">
      <thead><tr><th scope="col">{text(locale, "Entities", "Entitäten")}</th>
        <th scope="col">{text(locale, "Relationship and evidence", "Beziehung und Beleg")}</th></tr></thead>
      <tbody>{rows.map((edge) => <EdgeRow key={edge.id} edge={edge} names={names} workspaceId={payload.workspace_id} onSelect={onSelect} />)}</tbody>
    </table></div> : null}
    {found.length > rows.length ? <button type="button" className="admin-panel__action-btn" onClick={() => setLimit(limit + ROWS)}>
      {text(locale, "Show more relationships", "Weitere Beziehungen zeigen")}</button> : null}
  </details>;
}

export function EntityGraphRelationships({ payload, onSelect }: Props) {
  const locale = useLocale();
  const mentions = payload.edges.filter((edge) => edge.layer === "evidence");
  const relationships = payload.edges.filter((edge) => edge.layer !== "evidence");
  return <>
    {relationships.length ? <EdgeTable title={text(locale, "All relationships in this view", "Alle Beziehungen in dieser Ansicht")}
      edges={relationships} payload={payload} onSelect={onSelect} /> : null}
    {mentions.length ? <EdgeTable title={text(locale, "Text mentions in this view", "Texterwähnungen in dieser Ansicht")}
      edges={mentions} payload={payload} onSelect={onSelect} /> : null}
  </>;
}
