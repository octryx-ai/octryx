// Parts of Admin › Connections › Databases: the two tables, the open database's side panel and its footer, and the
// pause and remove requests.
import type { ReactNode } from "react";

import { text as t, useLocale, type Locale } from "../../../i18n/index";
import { TimeText } from "../../../features/format/TimeText";
import { ManagedDatabaseConnectorCard } from "../connectorsTab/ManagedDatabaseConnectorCard";
import { AutomationIcon } from "../automation/AutomationIcon";
import { DataTable, type DataTableColumn } from "../../../layout/DataTable";
import { EmptyLine } from "../../../layout/EmptyLine";
import { SidePanel } from "../../../layout/SidePanel";
import { StatusLabel } from "../../../layout/StatusLabel";
import {
  databaseIconKind,
  databaseState,
  databaseTypeLabel,
  queryBy,
  queryResult,
  type DatabaseCard,
  type RecentQuery,
} from "./databasePresenters";

const databaseColumns = (locale: Locale): DataTableColumn<DatabaseCard>[] => [
  { key: "name", header: "Name", grow: true, render: (connector) => (
    <span className="admin-detail-name">
      <AutomationIcon kind={databaseIconKind(connector.db_type)} small />
      {connector.name}
    </span>
  ) },
  { key: "type", header: t(locale, "Type", "Typ"), nowrap: true, render: (connector) => databaseTypeLabel(connector.db_type) },
  { key: "tools", header: t(locale, "Query tools", "Abfragewerkzeuge"), nowrap: true, align: "end", render: (connector) => String(connector.tool_count) },
  { key: "state", header: t(locale, "State", "Status"), nowrap: true, render: (connector) => {
    const row = databaseState(connector, locale);
    return <StatusLabel label={row.label} tone={row.tone} title={row.title} />;
  } },
];

const queryColumns = (locale: Locale): DataTableColumn<RecentQuery>[] => [
  { key: "time", header: t(locale, "Time", "Zeit"), nowrap: true, render: (query) => <TimeText value={query.started_at} mode="recent" /> },
  { key: "tool", header: t(locale, "Tool", "Werkzeug"), nowrap: true, render: (query) => query.tool },
  { key: "database", header: t(locale, "Database", "Datenbank"), nowrap: true, render: (query) => query.database },
  { key: "by", header: t(locale, "By", "Von"), nowrap: true, render: (query) => queryBy(query) || "—" },
  { key: "result", header: t(locale, "Result", "Ergebnis"), grow: true, render: (query) => {
    const result = queryResult(query, locale);
    if (!result.failed) return result.text;
    return <><StatusLabel label={t(locale, "Failed", "Fehlgeschlagen")} title={result.text || undefined} />{result.text ? ` ${result.text}` : null}</>;
  } },
];

export function DatabasePanelFooter({
  open,
  busy,
  error,
  removing,
  onRemove,
  onTogglePause,
}: {
  open: DatabaseCard;
  busy: boolean;
  error: string | null;
  removing: boolean;
  onRemove: () => void;
  onTogglePause: () => void;
}) {
  const locale = useLocale();
  return (
    <>
      {/* Remove (destructive, confirmed by name) stands apart on the left; Pause/Resume is the panel's action. */}
      <button type="button" className="admin-panel__danger-btn databases-page__remove" disabled={busy}
        onClick={onRemove} data-testid="database-remove">
        {t(locale, "Remove…", "Entfernen…")}
      </button>
      {error && !removing ? <span className="automation-tone--error" role="alert">{error}</span> : null}
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={onTogglePause}
        data-testid="database-pause">
        {open.is_active ? t(locale, "Pause", "Pausieren") : t(locale, "Resume", "Fortsetzen")}
      </button>
    </>
  );
}

export function DatabasesTable({
  cards,
  shown,
  openId,
  onOpen,
  onAdd,
}: {
  cards: DatabaseCard[];
  shown: DatabaseCard[];
  openId: string | null;
  onOpen: (connector: DatabaseCard) => void;
  onAdd: () => void;
}) {
  const locale = useLocale();
  return (
    <DataTable<DatabaseCard>
      label={t(locale, "Databases", "Datenbanken")}
      testId="database-grid"
      rows={shown}
      rowKey={(connector) => connector.id}
      selectedKey={openId}
      onOpen={(connector) => onOpen(connector)}
      empty={{
        text: cards.length ? t(locale, "Nothing needs attention.", "Kein Handlungsbedarf.") : t(locale, "No databases yet.", "Noch keine Datenbanken."),
        action: cards.length ? undefined : { label: t(locale, "Add database", "Datenbank hinzufügen"), onClick: onAdd },
        testId: "database-empty",
      }}
      columns={databaseColumns(locale)}
    />
  );
}

export function RecentQueriesTable({ queries, onReload }: { queries: RecentQuery[] | null; onReload: () => void }) {
  const locale = useLocale();
  if (queries === null) {
    return <EmptyLine text={t(locale, "The recent queries could not be loaded.", "Die letzten Abfragen konnten nicht geladen werden.")}
      action={{ label: t(locale, "Reload", "Neu laden"), onClick: onReload }}
      testId="database-queries-error" />;
  }
  return (
    <DataTable<RecentQuery>
      label={t(locale, "Recent queries by agents", "Letzte Abfragen von Agenten")}
      testId="database-queries"
      rows={queries}
      rowKey={(query) => query.id}
      empty={{ text: t(locale, "No queries by agents yet.", "Noch keine Abfragen von Agenten."), testId: "database-queries-empty" }}
      columns={queryColumns(locale)}
    />
  );
}

export function DatabaseSidePanel({
  open,
  state,
  ctx,
  onClose,
  footer,
}: {
  open: DatabaseCard;
  state: ReturnType<typeof databaseState>;
  ctx: Record<string, unknown>;
  onClose: () => void;
  footer: ReactNode;
}) {
  return (
    <SidePanel title={open.name} subtitle={databaseTypeLabel(open.db_type)} testId="database-panel"
      onClose={onClose}
      headerActions={<StatusLabel label={state.label} tone={state.tone} title={state.title} testId="database-state" />}
      footer={footer}>
      {state.title ? <p className="databases-page__fact">{state.title}</p> : null}
      <ManagedDatabaseConnectorCard connector={open} ctx={ctx} inDrawer />
    </SidePanel>
  );
}
