import { useCallback, useEffect, useState } from "react";

import { text as t, useLocale } from "../../../i18n/index";
import { ConfirmDialog } from "../../../features/confirm/ConfirmDialog";
import { AddDatabaseConnectorModal } from "../connectorsTab/AddDatabaseConnectorModal";
import { AddDatabaseToolModal } from "../connectorsTab/AddDatabaseToolModal";
import "../automation/automationPages.css";
import "../../../features/navigation/adminDetailFacts.css";
import "./databases.css";
import { AdminHeaderActions } from "../../../features/navigation/AdminHeaderSlot";
import { SegmentedTabs } from "../../../layout/SegmentedTabs";
import { databaseNeedsAttention, databaseState, type DatabaseCard, type RecentQuery } from "./databasePresenters";
import {
  DatabasePanelFooter,
  DatabaseSidePanel,
  DatabasesTable,
  RecentQueriesTable,
} from "./databasesTabParts";
import { removeDatabase, togglePauseDatabase } from "./databaseRequests";

type AdminDatabasesTabProps = { ctx: Record<string, unknown> };

// Admin › Connections › Databases: one full-width table of databases with the query
// tool count and a real health check; a row opens the database in the side panel; the recent queries by agents are a
// second table below. The safety rules and what the states mean are in the page help (help/admin/databases.md).
export function AdminDatabasesTab({ ctx }: AdminDatabasesTabProps) {
  const locale = useLocale();
  const {
    databaseConnectors = [],
    expandedDatabaseConnector,
    handleExpandDatabaseConnector,
    handleDeleteDatabaseConnector,
    readJson,
    resetDatabaseConnectorForm,
    setDatabaseConnectorError,
    setDatabaseConnectors,
    setShowAddDatabaseConnector,
  } = ctx as Record<string, any>;
  // Null when the last load failed: that is not the same as "no queries".
  const [queries, setQueries] = useState<RecentQuery[] | null>([]);
  const [filter, setFilter] = useState<"all" | "attention">("all");
  const [removing, setRemoving] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadQueries = useCallback(() => loadRecentQueries(readJson, setQueries), [readJson]);
  useEffect(() => { void loadQueries(); }, [loadQueries]);

  const cards = databaseConnectors as DatabaseCard[];
  const attention = cards.filter(databaseNeedsAttention);
  const shown = filter === "attention" ? attention : cards;
  const open = cards.find((connector) => connector.id === expandedDatabaseConnector) ?? null;

  const openAdd = () => {
    setDatabaseConnectorError(null);
    resetDatabaseConnectorForm();
    setShowAddDatabaseConnector(true);
  };

  const togglePause = (connector: DatabaseCard) => togglePauseDatabase(connector, { readJson, setDatabaseConnectors, setBusy, setError });
  const remove = (connector: DatabaseCard) => removeDatabase(connector, { handleDeleteDatabaseConnector, setRemoving, setBusy, setError });
  const state = open ? databaseState(open, locale) : null;

  return (
    <div className="databases-page">
      <DatabasesHeader filter={filter} setFilter={setFilter} total={cards.length} attention={attention.length} onAdd={openAdd} />
      <DatabasesTable cards={cards} shown={shown} openId={open?.id ?? null} onOpen={handleExpandDatabaseConnector}
        onAdd={openAdd} />

      <h2 className="databases-page__section">{t(locale, "Recent queries", "Letzte Abfragen")}</h2>
      <RecentQueriesTable queries={queries} onReload={() => void loadQueries()} />

      {open && state ? (
        <DatabaseSidePanel open={open} state={state} ctx={ctx} onClose={() => handleExpandDatabaseConnector(open)} footer={
          <DatabasePanelFooter open={open} busy={busy} error={error} removing={removing}
            onRemove={() => { setError(null); setRemoving(true); }} onTogglePause={() => void togglePause(open)} />
        } />
      ) : null}
      {open && removing ? <RemoveDatabaseConfirm name={open.name} busy={busy} error={error} onCancel={() => setRemoving(false)}
        onConfirm={() => void remove(open)} /> : null}
      <AddDatabaseConnectorModal ctx={ctx} />
      <AddDatabaseToolModal ctx={ctx} />
    </div>
  );
}

async function loadRecentQueries(readJson: (url: string) => Promise<any>, setQueries: (rows: RecentQuery[] | null) => void) {
  try {
    setQueries(await readJson("/admin/chat/api/panel/database-query-runs?limit=10"));
  } catch {
    setQueries(null);
  }
}

type Filter = "all" | "attention";

function DatabasesHeader({
  filter,
  setFilter,
  total,
  attention,
  onAdd,
}: {
  filter: Filter;
  setFilter: (filter: Filter) => void;
  total: number;
  attention: number;
  onAdd: () => void;
}) {
  const locale = useLocale();
  return (
    <>
      <AdminHeaderActions>
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" onClick={onAdd}
          data-testid="database-add">
          {t(locale, "Add database", "Datenbank hinzufügen")}
        </button>
      </AdminHeaderActions>
      <SegmentedTabs label="Filter" size="small" idPrefix="database-filter" testId="database-filter" value={filter}
        onChange={(key) => setFilter(key as Filter)}
        tabs={[{ key: "all", label: t(locale, "All", "Alle"), count: total },
          { key: "attention", label: t(locale, "Needs attention", "Handlungsbedarf"), count: attention }]} />
    </>
  );
}

function RemoveDatabaseConfirm({
  name,
  busy,
  error,
  onCancel,
  onConfirm,
}: {
  name: string;
  busy: boolean;
  error: string | null;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const locale = useLocale();
  return (
    <ConfirmDialog title={t(locale, `Remove ${name}?`, `${name} entfernen?`)} confirmLabel={t(locale, "Remove database", "Datenbank entfernen")}
      typeToConfirm={name} busy={busy} error={error} onCancel={onCancel} onConfirm={onConfirm}>
      <p>{t(locale, "Its query tools disappear from every agent, the stored password is deleted and the removal is audited.",
        "Ihre Abfragewerkzeuge verschwinden aus allen Agenten, das gespeicherte Passwort wird gelöscht und das Entfernen wird protokolliert.")}</p>
    </ConfirmDialog>
  );
}
