import { useState } from "react";
import type { ReactNode } from "react";
import { accessModeOf } from "../../../../features/workspaceKnowledge/connectorConfig";
import type { SourceConnector } from "../../../../features/workspaceKnowledge/connectorTypes";
import { ActionMenu } from "../../../../features/workflowSurfaces/ActionMenu";
import { DataTable } from "../../../../layout/DataTable";
import type { DataTableColumn } from "../../../../layout/DataTable";
import { StatusLabel } from "../../../../layout/StatusLabel";
import type { StatusTone } from "../../../../layout/StatusLabel";
import type { EmptyLineProps } from "../../../../layout/EmptyLine";
import { countParts, nameWords, sourceName, sourceState } from "../../../../features/workspaceKnowledge/sources/sourceState";
import type { SourceState, SourceStateWord } from "../../../../features/workspaceKnowledge/sources/sourceState";
import { text, useLocale } from "../../../../i18n/index";
import type { Locale } from "../../../../i18n/index";
import { filterSources, NO_SOURCE_FILTER, sourceMenuItems } from "./sourceRowModel";
import type { SourceActions, SourceFilter } from "./sourceRowModel";
import { KnowledgeSourceFilters } from "./KnowledgeSourceFilters";
import { SourceRefreshButton } from "./SourceRefreshButton";
import { SourceTime } from "./SourceTime";
import { cadenceText, containerText, servedText, stateReasonText } from "./sourceStateText";
import { accessModeLabel, originText, stateLabel } from "./sourceWords";
import "./knowledge-sources.css";

type SourceRow = { type: "connector"; connector: SourceConnector } | { type: "uploads" };

// Colour only for exceptions (design system): a sync in progress is info, a source that needs someone or whose
// knowledge is out of date is attention; up to date, synced, paused and never synced are plain words.
const TONE: Record<SourceStateWord, StatusTone> = {
  Syncing: "info", "Needs attention": "attention", "Out of date": "attention", "Up to date": "neutral",
  Synced: "neutral", Paused: "neutral", "Never synced": "neutral",
};

// "Reads" takes a quarter of the width; the other columns take what their content needs (see the CSS).
const READS_COLUMN_WIDTH = "25%";

/** Text that wraps only between the given parts, never inside one. */
function Unbroken({ parts }: { parts: string[] }): ReactNode {
  return <>{parts.map((part, index) => <span key={index}>{index ? " " : null}<span className="knowledge-source__nowrap">{part}</span></span>)}</>;
}

/** A cell's content; on a phone the row is a card and the column's name stands beside the value. */
function Cell({ label, children }: { label: string; children: ReactNode }) {
  return <div className="knowledge-source__cell" data-label={label}>{children}</div>;
}

function sourceColumns(
  locale: Locale,
  state: (connector: SourceConnector) => SourceState,
  reason: (connector: SourceConnector) => string | null,
): DataTableColumn<SourceRow>[] {
  const head = {
    name: text(locale, "Source", "Quelle"), state: text(locale, "State", "Status"),
    synced: text(locale, "Last sync", "Letzte Synchronisierung"), kind: text(locale, "Kind", "Art"),
    scope: text(locale, "Reads", "Liest"), items: text(locale, "Items", "Elemente"),
  };
  // State and last sync stand next to the name, so problems and age are read in one pass. The table fits the page: the
  // name wraps between words only (never at a hyphen inside one), a count stays with its noun, "Reads" cuts a long
  // address with "…" (the full text in its tooltip).
  return [
    { key: "name", header: head.name, render: (row) => row.type === "uploads"
      ? <span className="knowledge-source__name-text" data-testid="knowledge-source-uploads">{text(locale, "Uploaded documents", "Hochgeladene Dokumente")}</span>
      : <>
        <strong className="knowledge-source__name" data-testid="knowledge-source" data-source={row.connector.connector_key}><Unbroken parts={nameWords(sourceName(row.connector))} /></strong>
        {state(row.connector).word === "Needs attention"
          ? <span className="knowledge-source__row-reason" data-testid="source-row-reason">{reason(row.connector)}</span> : null}
      </> },
    { key: "state", header: head.state, nowrap: true, render: (row) => {
      if (row.type === "uploads") return null;
      const { word } = state(row.connector);
      return <Cell label={head.state}><StatusLabel label={stateLabel(locale, word)} tone={TONE[word]} title={reason(row.connector) ?? undefined} testId="knowledge-source-state" /></Cell>;
    } },
    // The time and the cadence each stay on one line; on a narrow page the cadence moves under the time.
    { key: "synced", header: head.synced, render: (row) => row.type === "uploads" ? null
      : <Cell label={head.synced}><span data-testid="knowledge-source-synced">
        <span className="knowledge-source__nowrap"><SourceTime value={state(row.connector).lastSyncAt} /> ·</span>{" "}
        <span className="knowledge-source__nowrap">{cadenceText(locale, row.connector)}</span>
      </span></Cell> },
    { key: "kind", header: head.kind, nowrap: true, render: (row) => (
      <Cell label={head.kind}>{row.type === "uploads" ? "Upload" : originText(locale, row.connector.kind)}</Cell>) },
    { key: "scope", header: head.scope, width: READS_COLUMN_WIDTH, render: (row) => {
      const mode = row.type === "uploads" ? null : accessModeOf(row.connector);
      const reads = row.type === "uploads" ? text(locale, "Files members upload themselves", "Dateien, die Mitglieder selbst hochladen")
        : containerText(locale, row.connector) || "—";
      return (
        <Cell label={head.scope}><span className="knowledge-source__reads">
          <span className="knowledge-source__scope" title={reads}>{reads}</span>
          {mode ? <StatusLabel label={accessModeLabel(locale, mode)} tone="neutral" testId="knowledge-source-access" /> : null}
        </span></Cell>
      );
    } },
    { key: "items", header: head.items, align: "end", render: (row) => {
      if (row.type === "uploads") return null;
      const items = servedText(locale, row.connector);
      return <Cell label={head.items}>{items ? <Unbroken parts={countParts(items)} /> : "—"}</Cell>;
    } },
  ];
}

/** The Workspace's sources as one full-width table, then the uploaded documents as their own row. */
export function KnowledgeSourceList({ connectors, selectedKey, busy, runningKey, mayAuthor, actions, schedulingOn = true, empty, isGone }: {
  connectors: SourceConnector[]; selectedKey: string | null; busy: boolean; runningKey: string | null;
  mayAuthor: boolean; actions: SourceActions; schedulingOn?: boolean; empty?: EmptyLineProps;
  // Whether a source's connector is known not to be installed.
  isGone?: (connector: SourceConnector) => boolean;
}) {
  const locale = useLocale();
  const [filter, setFilter] = useState<SourceFilter>(NO_SOURCE_FILTER);
  const tableLabel = text(locale, "Sources", "Quellen");
  if (!connectors.length) {
    return <DataTable<SourceRow> label={tableLabel} columns={[]} rows={[]} rowKey={() => ""} empty={empty} testId="sources-table" />;
  }
  const state = (connector: SourceConnector) => sourceState(connector, connector.connector_key === runningKey, schedulingOn);
  const reason = (connector: SourceConnector) => stateReasonText(locale, connector, state(connector), schedulingOn);
  const filtered = Boolean(filter.kind || filter.state);
  const rows: SourceRow[] = filterSources(connectors, filter, (connector) => state(connector).word, selectedKey)
    .map((connector) => ({ type: "connector" as const, connector }));
  if (!filtered) rows.push({ type: "uploads" });
  const columns = sourceColumns(locale, state, reason);
  return (
    <div className="knowledge-source-list">
      {connectors.length > 1 || filtered ? <KnowledgeSourceFilters connectors={connectors} filter={filter} onChange={setFilter} /> : null}
      <DataTable<SourceRow> label={tableLabel} columns={columns} rows={rows} testId="sources-table"
        empty={{ text: text(locale, "No source matches these filters.", "Keine Quelle entspricht diesen Filtern.") }}
        rowKey={(row) => row.type === "uploads" ? "__uploads" : row.connector.connector_key}
        selectedKey={selectedKey}
        onOpen={(row) => (row.type === "uploads" ? actions.onOpenUploads() : actions.onShow(row.connector))}
        rowMenu={mayAuthor ? (row) => row.type === "uploads" ? null : (
          <span className="knowledge-source__actions">
            <SourceRefreshButton connector={row.connector} busy={busy} running={row.connector.connector_key === runningKey}
              gone={isGone?.(row.connector)} onRun={actions.onRun} />
            <ActionMenu row={{ objectName: sourceName(row.connector) }}
              items={sourceMenuItems(row.connector, { busy, running: row.connector.connector_key === runningKey, gone: isGone?.(row.connector), locale }, actions)} />
          </span>
        ) : undefined} />
    </div>
  );
}
