import { formatOfficeValue } from "./artifactPreviewUtils";

// One workbook row of the text view: its number and every filled cell.
export function SpreadsheetTextRow({
  record,
  index,
}: {
  record: Record<string, unknown>;
  index: number;
}) {
  const cells =
    record.cells && typeof record.cells === "object"
      ? Object.entries(record.cells as Record<string, unknown>)
      : [];
  return (
    <div className="artifact-preview__list-item">
      <div className="artifact-preview__list-meta">
        <span>{`Row ${String(record.row || index + 1)}`}</span>
      </div>
      <div className="artifact-preview__list-copy">
        {cells
          .map(([cell, value]) => `${cell}: ${formatOfficeValue(value)}`)
          .join(" | ")}
      </div>
    </div>
  );
}
