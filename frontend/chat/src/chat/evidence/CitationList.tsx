import { previewStatement } from "../../features/evidence/answerSourceLinks";
import type { ListSpec } from "../../foundry/contracts";
import { StandardList } from "../../foundry/StandardList";
import { StatusLabel } from "../../layout/StatusLabel";
import type { CitationRow } from "./citationRows";

function Statement({ text }: { text: string }) {
  const preview = previewStatement(text);
  if (preview === text) return <p className="answer-sources__statement">{text}</p>;
  return <details className="answer-sources__statement">
    <summary>{preview}</summary>
    <p>{text}</p>
  </details>;
}

function Source({ row, focused }: { row: CitationRow; focused: boolean }) {
  return <div className={`answer-sources__item${focused ? " answer-sources__item--focused" : ""}`}
    aria-current={focused ? "true" : undefined}>
    <a href={row.url} target="_blank" rel="noopener noreferrer" title="Opens in a new tab">{row.title}</a>
    <span className="answer-sources__location">{row.location}</span>
    <StatusLabel label={row.evidence ? "Evidence link" : "Unverified link"} tone={row.evidence ? "info" : "neutral"} />
  </div>;
}

export function CitationList({ rows, focusUrl }: { rows: readonly CitationRow[]; focusUrl: string | null }) {
  const spec: ListSpec<CitationRow> = {
    title: rows.length ? `${rows.length} cited ${rows.length === 1 ? "source" : "sources"}` : "Cited sources",
    empty: "No openable source links were cited in this answer.",
    keyOf: (row) => row.url,
    columns: [
      { id: "citation", label: "Citation", cell: (row) => row.number },
      { id: "source", label: "Source", cell: (row) => <Source row={row} focused={row.url === focusUrl} /> },
      { id: "statement", label: "Statement", cell: (row) => row.statements.length
        ? row.statements.map((statement) => <Statement key={statement} text={statement} />)
        : <span className="answer-sources__muted">None supplied</span> },
    ],
  };
  return <StandardList spec={spec} rows={rows} />;
}
