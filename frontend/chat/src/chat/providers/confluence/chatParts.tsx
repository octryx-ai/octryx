// The sections shared by the inline Confluence cards: header with status, stat tiles and the folded page lists.
import type { ToolEvent } from "../../../chatThreadTypes";
import { getToolRowTitle } from "../../messageBubbleHelpers";
import { toolStatusLabel } from "../../toolStatusLabel";

export function InlineToolHeader({
  badge,
  status,
}: {
  badge: string;
  status: ToolEvent["status"];
}) {
  return (
    <div className="tool-inline__header">
      <span className="tool-inline__badge">{badge}</span>
      <span className={`tool-inline__status tool-inline__status--${status}`}>
        {toolStatusLabel(status)}
      </span>
    </div>
  );
}

export function InlineToolStats({
  stats,
}: {
  stats: { label: string; value: number }[];
}) {
  return (
    <div className="tool-inline__stats">
      {stats.map(({ label, value }) => (
        <div key={label} className="tool-inline__stat">
          <span className="tool-inline__stat-value">{value}</span>
          <span className="tool-inline__stat-label">{label}</span>
        </div>
      ))}
    </div>
  );
}

// A folded list of pages; nothing is shown when the tool reported none.
export function ToolRowDetails({
  summary,
  rows,
  metaFormatter,
}: {
  summary: string;
  rows: Record<string, unknown>[];
  metaFormatter: (row: Record<string, unknown>) => string | null;
}) {
  if (!rows.length) return null;
  return (
    <details className="tool-inline__details">
      <summary className="tool-inline__summary">{summary}</summary>
      <div className="tool-inline__row-list">
        {rows.map((row, index) => {
          const meta = metaFormatter(row);
          return (
            <div
              key={`${getToolRowTitle(row)}-${index}`}
              className="tool-inline__row-item"
            >
              <div className="tool-inline__row-title">{getToolRowTitle(row)}</div>
              {meta ? <div className="tool-inline__row-meta">{meta}</div> : null}
            </div>
          );
        })}
      </div>
    </details>
  );
}
