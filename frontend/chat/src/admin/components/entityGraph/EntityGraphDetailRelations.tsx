// The selected entity's available relationships as scan-friendly rows: direction and the other entity,
// the relation in words (raw code in the tooltip), the statement it was read from and its source. A
// relationship whose two ends are the same stored entity is labelled as such, never hidden.

import { useState } from "react";
import { text, useLocale } from "../../../i18n/index";
import type { RelationRow } from "./entityGraphDetailModel";
import { filterByText } from "./entityGraphFilter";
import { EntityGraphCitation } from "./EntityGraphCitation";
import { EntityGraphFilterField } from "./EntityGraphFilterField";

type Props = {
  rows: RelationRow[];
  workspaceId: string;
  onSelect: (id: string) => void;
  onFocusNode: (id: string) => void;
};
type RowProps = Pick<Props, "onSelect" | "onFocusNode"> & { row: RelationRow };

// Fewer rows than this are read faster than they are filtered.
const FILTER_FROM = 9;

function Peer({ row, onSelect, onFocusNode }: RowProps) {
  const locale = useLocale();
  const title = row.peerInView
    ? text(locale, `Show the details of ${row.peerName}`, `Details zu ${row.peerName} zeigen`)
    : text(locale, `Show the neighbourhood of ${row.peerName} (not in this view)`, `Umgebung von ${row.peerName} zeigen (nicht in dieser Ansicht)`);
  return <button type="button" className="entity-graph__link" title={title}
    onClick={() => (row.peerInView ? onSelect(row.peerId) : onFocusNode(row.peerId))}>
    {row.peerName}
  </button>;
}

function Relation({ row }: { row: RelationRow }) {
  return <span className="entity-graph__relation-type" title={row.code}>{row.relation}</span>;
}

function Heading({ row, onSelect, onFocusNode }: RowProps) {
  const locale = useLocale();
  if (row.kind === "self") {
    return <>
      <span className="entity-graph__relation-dir" aria-hidden="true">↻</span>
      <Relation row={row} />{" "}
      <span className="entity-graph__self">
        {text(locale, "refers to itself (same entity on both ends)", "verweist auf sich selbst (gleiche Entität an beiden Enden)")}</span>
    </>;
  }
  if (row.kind === "out") {
    return <>
      <span className="entity-graph__relation-dir" aria-hidden="true">→</span>
      <span className="entity-graph__sr-only">{text(locale, "This entity ", "Diese Entität ")}</span>
      <Relation row={row} />{" "}
      <Peer row={row} onSelect={onSelect} onFocusNode={onFocusNode} />
    </>;
  }
  return <>
    <span className="entity-graph__relation-dir" aria-hidden="true">←</span>
    <Peer row={row} onSelect={onSelect} onFocusNode={onFocusNode} />{" "}
    <Relation row={row} />{" "}
    <span className="entity-graph__relation-this">{text(locale, "this entity", "diese Entität")}</span>
  </>;
}

function RowEvidence({ row, workspaceId }: { row: RelationRow; workspaceId: string }) {
  const locale = useLocale();
  const { provenance } = row.source;
  if (!provenance) return <EntityGraphCitation evidence={row.source} workspaceId={workspaceId} />;
  return <div>
    {provenance.citations.map((item) => <EntityGraphCitation key={item.evidence_key} evidence={item} workspaceId={workspaceId} />)}
    {provenance.path_evidence?.map((item) => <div key={item.revision_id}>{text(locale, "Repository path", "Repository-Pfad")}
      <EntityGraphCitation evidence={item} workspaceId={workspaceId} /></div>)}
    {provenance.source_links?.map((item) => <div key={item.revision_id}>
      {text(locale, "Source only · No passage verified", "Nur Quelle · Keine Textstelle geprüft")}
      <EntityGraphCitation evidence={item} workspaceId={workspaceId} /></div>)}
    {provenance.state === "unverified" && <span>{text(locale, "No verified evidence", "Kein geprüfter Beleg")}</span>}
  </div>;
}

export function EntityGraphDetailRelations({ rows, workspaceId, onSelect, onFocusNode }: Props) {
  const locale = useLocale();
  const [term, setTerm] = useState("");
  if (!rows.length) return <p className="admin-panel__note">
    {text(locale, "No readable relationships are available for this entity.", "Für diese Entität sind keine lesbaren Beziehungen verfügbar.")}</p>;
  const shown = filterByText(rows, term, (row) => [row.peerName, row.relation, row.code, row.source.description,
    row.source.citation, row.source.source_title]);
  return <>
    {rows.length >= FILTER_FROM
      ? <EntityGraphFilterField value={term} onChange={setTerm} shown={shown.length} total={rows.length} /> : null}
    <ol className="entity-graph__relations">
      {shown.map((row) => <li key={row.key}
        className={`entity-graph__relation${row.inView ? "" : " entity-graph__relation--outside"}`}>
        <div className="entity-graph__relation-head">
          <Heading row={row} onSelect={onSelect} onFocusNode={onFocusNode} />
          {row.inView ? null : <span className="entity-graph__relation-scope">{text(locale, "not in this view", "nicht in dieser Ansicht")}</span>}
        </div>
        {row.source.description ? <p className="entity-graph__relation-statement">{row.source.description}</p> : null}
        <RowEvidence row={row} workspaceId={workspaceId} />
      </li>)}
    </ol>
  </>;
}
