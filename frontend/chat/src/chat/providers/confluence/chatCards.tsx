import type { InlineToolProps } from "../chatTypes";
import { getToolRows } from "../../messageBubbleHelpers";
import {
  InlineToolHeader,
  InlineToolStats,
  ToolRowDetails,
} from "./chatParts";

function numberOr<Fallback>(value: unknown, fallback: Fallback): number | Fallback {
  return typeof value === "number" ? value : fallback;
}

function stringOr(value: unknown, fallback: string): string {
  return typeof value === "string" ? value : fallback;
}

function currentVersionText(row: Record<string, unknown>): string | null {
  const currentVersion = numberOr(row.current_version, null);
  return currentVersion !== null ? `Version ${currentVersion}` : null;
}

function changedVersionText(row: Record<string, unknown>): string | null {
  const currentVersion = numberOr(row.current_version, null);
  const storedVersion = numberOr(row.stored_version, null);
  if (currentVersion !== null && storedVersion !== null) {
    return `Version ${storedVersion} -> ${currentVersion}`;
  }
  return currentVersionText(row);
}

function knowledgeKeyText(row: Record<string, unknown>): string | null {
  const key = stringOr(row.key, "");
  return key ? `Knowledge key ${key}` : null;
}

function skippedErrorText(row: Record<string, unknown>): string | null {
  return stringOr(row.error, "") || null;
}

export function ConfluenceDeltaInline({ event, result }: InlineToolProps) {
  return (
    <section className="tool-inline tool-inline--confluence-delta">
      <InlineToolHeader badge="Confluence delta" status={event.status} />
      <div className="tool-inline__title">
        {stringOr(result.project_name, "Project")}
        <span className="tool-inline__exit">
          {numberOr(result.total_pages, 0)} visible pages
        </span>
      </div>
      <InlineToolStats
        stats={[
          { label: "new", value: numberOr(result.new_count, 0) },
          { label: "changed", value: numberOr(result.changed_count, 0) },
          { label: "removed", value: numberOr(result.removed_count, 0) },
          { label: "unchanged", value: numberOr(result.unchanged_count, 0) },
        ]}
      />
      <ToolRowDetails
        summary="View new pages"
        rows={getToolRows(result.new_pages)}
        metaFormatter={currentVersionText}
      />
      <ToolRowDetails
        summary="View changed pages"
        rows={getToolRows(result.changed_pages)}
        metaFormatter={changedVersionText}
      />
      <ToolRowDetails
        summary="View removed pages"
        rows={getToolRows(result.removed_pages)}
        metaFormatter={knowledgeKeyText}
      />
    </section>
  );
}

export function ConfluenceSyncInline({ event, result }: InlineToolProps) {
  return (
    <section className="tool-inline tool-inline--confluence-sync">
      <InlineToolHeader badge="Knowledge sync" status={event.status} />
      <div className="tool-inline__title">
        {stringOr(result.project_name, "Project")}
        <span className="tool-inline__exit">
          {stringOr(result.mode, "incremental")}
        </span>
      </div>
      <InlineToolStats
        stats={[
          { label: "scanned", value: numberOr(result.pages_scanned, 0) },
          { label: "changed", value: numberOr(result.pages_changed, 0) },
          { label: "unchanged", value: numberOr(result.pages_unchanged, 0) },
          { label: "removed", value: numberOr(result.removed_count, 0) },
        ]}
      />
      <div className="tool-inline__meta-row">
        <span>{numberOr(result.created_count, 0)} created</span>
        <span>{numberOr(result.updated_count, 0)} updated</span>
      </div>
      <ToolRowDetails
        summary="View skipped pages"
        rows={getToolRows(result.skipped_pages)}
        metaFormatter={skippedErrorText}
      />
    </section>
  );
}
