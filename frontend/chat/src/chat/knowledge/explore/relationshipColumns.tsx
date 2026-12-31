import { text, type Locale } from "../../../i18n/index";
import { EntityName, LabelledCell, MatchCell } from "./RelationshipCells";
import { RelationshipSource } from "./RelationshipSource";
import type { DataTableColumn } from "../../../layout/DataTable";
import { presentFact } from "../relationshipPresenter";
import type { ExploreFact } from "./exploreModel";

export type RelationshipRow = { fact: ExploreFact; key: string };

// The Match column exists only for a search; it says why the server's result is in the list.
// A cell without a value renders nothing, so the phone card leaves its label out too.
export function relationshipColumns(onSelect: (name: string) => void, term: string, locale: Locale = "en"): DataTableColumn<RelationshipRow>[] {
  const columns: DataTableColumn<RelationshipRow>[] = [
    { key: "subject", header: text(locale, "Subject", "Subjekt"), width: "22%",
      render: ({ fact }) => <LabelledCell label={text(locale, "Subject", "Subjekt")}><EntityName name={presentFact(fact, locale).subject} onSelect={onSelect} /></LabelledCell> },
    { key: "relation", header: text(locale, "Relationship", "Beziehung"), width: "16%", nowrap: true,
      render: ({ fact }) => {
        const view = presentFact(fact, locale);
        return <LabelledCell label={text(locale, "Relationship", "Beziehung")}><span title={view.headline}>{view.relation}</span></LabelledCell>;
      } },
    { key: "object", header: text(locale, "Object", "Objekt"), width: "22%",
      render: ({ fact }) => {
        const object = presentFact(fact, locale).object;
        return object ? <LabelledCell label={text(locale, "Object", "Objekt")}><EntityName name={object} onSelect={onSelect} /></LabelledCell> : null;
      } },
    { key: "version", header: "Version", width: "8rem", nowrap: true,
      render: ({ fact }) => (fact.version ? <LabelledCell label="Version">{fact.version}</LabelledCell> : null) },
    { key: "source", header: text(locale, "Source", "Quelle"), grow: true,
      render: ({ fact }) => <LabelledCell label={text(locale, "Source", "Quelle")}><RelationshipSource fact={fact} /></LabelledCell> },
  ];
  if (term) columns.splice(3, 0, { key: "match", header: text(locale, "Match", "Treffer"), minWidth: "12rem", render: ({ fact }) => <MatchCell fact={fact} term={term} /> });
  return columns;
}
