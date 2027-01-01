import { useCallback, useEffect, useMemo, useState } from "react";

import { text as t, useLocale, type Locale } from "../../../i18n/index";
import { TimeText } from "../../../features/format/TimeText";
import { useInstalledConnectors } from "../../../features/connectors/installedConnectors";
import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { providerModels } from "../../providers/installedModels";
import { isInstalled } from "../../config/installedProviders";
import { AdminHeaderActions } from "../../../features/navigation/AdminHeaderSlot";
import { DataTable, type DataTableColumn } from "../../../layout/DataTable";
import { EmptyLine } from "../../../layout/EmptyLine";
import { SegmentedTabs } from "../../../layout/SegmentedTabs";
import { StatusLabel } from "../../../layout/StatusLabel";
import { AddConnectionPanel } from "./AddConnectionPanel";
import { ConnectionDetailPanel } from "./ConnectionDetailPanel";
import { listConnections, loadConnectionTypes, type ListResult } from "./connectionsApi";
import { typeLabel, type ConnectionType } from "./connectionTypes";
import {
  availableInText,
  connectionAddress,
  connectorSettingsAddress,
  readConnectionAddress,
  stateWord,
  usesText,
  type ConnectionRow,
  type ConnectionState,
  type WorkspaceRef,
} from "./connectionsModel";
import "./connections.css";

// Admin › Connections: every connection once, with where it is
// available, what it is used for, how many workspaces narrow it, and its state. A row opens it in the side panel
// (?connection=<id>, "Open as page" adds connection_view=page). When the server keeps no central connections (404),
// the page says so in one line and links the setup pages; it never shows stand-in data. "Connector settings" (header,
// and a connection's ⋯ menu for its type) opens the page for built-in connector setup and private hosts.

export const CONNECTIONS_PENDING = "Connections arrive with the central configuration.";

const STATE_FILTERS: Array<"all" | ConnectionState> = ["all", "failing", "untested", "ok", "disabled"];

function readAddress() {
  return typeof window === "undefined" ? { id: "", page: false } : readConnectionAddress(window.location.search);
}

function openConnectorSettingsAddress(type: string) {
  if (typeof window === "undefined" || !window.history?.replaceState) return;
  window.history.replaceState(window.history.state, "", `${window.location.pathname}${connectorSettingsAddress(window.location.search, type)}`);
}

// The connection opened as its own page (connection_view=page) at the current address.
function connectionPageHref(id: string) {
  return `${typeof window === "undefined" ? "" : window.location.pathname}${connectionAddress(typeof window === "undefined" ? "" : window.location.search, id, true)}`;
}

function writeAddress(id: string, page = false) {
  if (typeof window === "undefined" || !window.history?.replaceState) return;
  window.history.replaceState(window.history.state, "", `${window.location.pathname}${connectionAddress(window.location.search, id, page)}`);
}

// The page's list, filters, open connection and connection types, loaded on mount.
function useConnectionsState() {
  const [result, setResult] = useState<ListResult | null>(null);
  const [stateFilter, setStateFilter] = useState<"all" | ConnectionState>("all");
  const [typeFilter, setTypeFilter] = useState("");
  const [open, setOpen] = useState(readAddress);
  const [adding, setAdding] = useState(false);
  const [connectionTypes, setConnectionTypes] = useState<ConnectionType[]>([]);

  const load = useCallback(async () => setResult(await listConnections()), []);
  useEffect(() => {
    void load();
  }, [load]);
  useEffect(() => {
    let current = true;
    void loadConnectionTypes().then((next) => { if (current) setConnectionTypes(next); });
    return () => { current = false; };
  }, []);
  return { result, stateFilter, setStateFilter, typeFilter, setTypeFilter, open, setOpen, adding, setAdding, connectionTypes, load };
}

// The loaded connections, their types, and what the filters show and count.
function useConnectionRows(result: ListResult | null, typeFilter: string, stateFilter: "all" | ConnectionState) {
  const rows = useMemo(() => (result?.kind === "ok" ? result.connections : []), [result]);
  const types = useMemo(() => Array.from(new Set(rows.map((row) => row.type))).sort(), [rows]);
  // The state counts follow the type filter, so each one is what choosing that state shows.
  const ofType = rows.filter((row) => !typeFilter || row.type === typeFilter);
  const inState = (key: "all" | ConnectionState) => ofType.filter((row) => key === "all" || row.state === key);
  const shown = inState(stateFilter);
  const counts = (key: "all" | ConnectionState) => inState(key).length;
  return { rows, types, shown, counts };
}

function connectionColumns(connectionTypes: ConnectionType[], locale: Locale): DataTableColumn<ConnectionRow>[] {
  return [
    { key: "name", header: "Name", grow: true, render: (row) => (
      <>{row.name}{row.canEdit ? null : (
        <span className="connections__readonly" title={t(locale, "Managed by the platform", "Von der Plattform verwaltet")}>
          {t(locale, " · read only", " · schreibgeschützt")}
        </span>
      )}</>
    ) },
    { key: "type", header: t(locale, "Type", "Typ"), nowrap: true, render: (row) => typeLabel(row.type, connectionTypes) },
    { key: "state", header: t(locale, "State", "Status"), nowrap: true, render: (row) => {
      const word = stateWord(row.state, locale);
      return <StatusLabel label={word.label} tone={word.tone} title={row.stateReason || undefined} />;
    } },
    { key: "available", header: t(locale, "Available in", "Verfügbar in"), nowrap: true,
      render: (row) => availableInText(row.availableIn, row.workspaces, locale) },
    { key: "uses", header: t(locale, "Uses", "Verwendung"), nowrap: true, render: (row) => usesText(row.uses, locale) },
    { key: "deviations", header: t(locale, "Deviations", "Abweichungen"), nowrap: true, align: "end",
      render: (row) => (row.deviationCount ? String(row.deviationCount) : "—") },
    { key: "tested", header: t(locale, "Last tested", "Zuletzt getestet"), nowrap: true,
      render: (row) => <TimeText value={row.lastTestedAt} mode="recent" fallback={t(locale, "Never", "Nie")} /> },
  ];
}

function ConnectionsPending({ onOpenConnectors }: { onOpenConnectors: () => void }) {
  const locale = useLocale();
  const installed = useInstalledConnectors();
  return (
    <section className="connections" data-testid="connections-pending">
      <EmptyLine text={t(locale, CONNECTIONS_PENDING, "Verbindungen kommen mit der zentralen Konfiguration.")} testId="connections-pending-line" />
      <p className="connections__links">
        <span>{t(locale, "Today in:", "Derzeit unter:")}</span>
        <button type="button" className="ds-link-button" onClick={onOpenConnectors}>Connectors</button>
        <a href="/chat?area=coding&coding_view=repositories&return_to=admin-connections">Repositories</a>
        {providerModels.map(({ key, connectionLink }) => connectionLink && isInstalled(installed, key) ? (
          <a key={key} href={connectionLink.href}>{connectionLink.label(locale)}</a>
        ) : null)}
      </p>
    </section>
  );
}

type ConnectionsFiltersProps = {
  stateFilter: "all" | ConnectionState;
  setStateFilter: (filter: "all" | ConnectionState) => void;
  typeFilter: string;
  setTypeFilter: (type: string) => void;
  types: string[];
  connectionTypes: ConnectionType[];
  counts: (key: "all" | ConnectionState) => number;
};

function ConnectionsFilters({ stateFilter, setStateFilter, typeFilter, setTypeFilter, types, connectionTypes, counts }: ConnectionsFiltersProps) {
  const locale = useLocale();
  return (
    <div className="connections__filters">
      <SegmentedTabs label={t(locale, "State", "Status")} size="small" idPrefix="connections-state" value={stateFilter} testId="connections-state-filter"
        tabs={STATE_FILTERS.map((key) => ({ key, label: key === "all" ? t(locale, "All", "Alle") : stateWord(key, locale).label, count: counts(key) }))}
        onChange={(key) => setStateFilter(key as "all" | ConnectionState)} />
      {types.length > 1 ? (
        <select className="admin-panel__input connections__type-filter" aria-label={t(locale, "Type", "Typ")} value={typeFilter}
          onChange={(event) => setTypeFilter(event.target.value)} data-testid="connections-type-filter">
          <option value="">{t(locale, "All types", "Alle Typen")}</option>
          {types.map((type) => <option key={type} value={type}>{typeLabel(type, connectionTypes)}</option>)}
        </select>
      ) : null}
    </div>
  );
}

function ConnectionsHeaderActions({ onConnectorSettings, onAdd }: { onConnectorSettings: () => void; onAdd: () => void }) {
  const locale = useLocale();
  return (
    <AdminHeaderActions>
      <button type="button" className="admin-panel__action-btn" onClick={onConnectorSettings}
        data-testid="connections-connector-settings">{t(locale, "Connector settings", "Connector-Einstellungen")}</button>
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" onClick={onAdd}
        data-testid="connections-add">{t(locale, "Add connection", "Verbindung hinzufügen")}</button>
    </AdminHeaderActions>
  );
}

export function ConnectionsPage({ projects, isAdmin = false }: { projects: WorkspaceRef[]; isAdmin?: boolean }) {
  const locale = useLocale();
  const { openAdminTab } = useAdminNavigation();
  const {
    result, stateFilter, setStateFilter, typeFilter, setTypeFilter, open, setOpen, adding, setAdding, connectionTypes, load,
  } = useConnectionsState();

  const select = (id: string, page = false) => {
    setOpen({ id, page });
    writeAddress(id, page);
  };
  const openConnectorSettings = (type = "") => {
    openConnectorSettingsAddress(type);
    openAdminTab("connectors");
  };

  const { rows, types, shown, counts } = useConnectionRows(result, typeFilter, stateFilter);

  if (result?.kind === "needs_configuration") return <ConnectionsPending onOpenConnectors={() => openAdminTab("connectors")} />;

  const detail = open.id ? (
    <ConnectionDetailPanel id={open.id} workspaces={projects} types={connectionTypes} mode={open.page ? "page" : "panel"}
      pageHref={connectionPageHref(open.id)} onClose={() => select("")} onChanged={() => void load()}
      onDeleted={() => select("")} onOpenConnectorSettings={openConnectorSettings} isAdmin={isAdmin} />
  ) : null;
  if (open.id && open.page) return <section className="connections" data-testid="connections-page">{detail}</section>;

  return (
    <section className="connections" data-testid="connections-page">
      <ConnectionsHeaderActions onConnectorSettings={() => openConnectorSettings()} onAdd={() => setAdding(true)} />
      {result?.kind === "error" ? (
        <EmptyLine text={result.message} action={{ label: t(locale, "Try again", "Erneut versuchen"), onClick: () => void load() }} testId="connections-error" />
      ) : (
        <>
          <ConnectionsFilters stateFilter={stateFilter} setStateFilter={setStateFilter} typeFilter={typeFilter} setTypeFilter={setTypeFilter}
            types={types} connectionTypes={connectionTypes} counts={counts} />
          <DataTable<ConnectionRow>
            label={t(locale, "Connections", "Verbindungen")} testId="connections-table" loading={result === null}
            loadingLabel={t(locale, "connections", "Verbindungen")}
            rows={shown} rowKey={(row) => row.id} selectedKey={open.id || null} onOpen={(row) => select(row.id)}
            empty={rows.length ? { text: t(locale, "No connection matches this filter.", "Keine Verbindung entspricht diesem Filter.") }
              : { text: t(locale, "No connection yet.", "Noch keine Verbindung."),
                  action: { label: t(locale, "Add connection", "Verbindung hinzufügen"), onClick: () => setAdding(true) } }}
            columns={connectionColumns(connectionTypes, locale)}
          />
        </>
      )}
      {detail}
      {adding ? (
        <AddConnectionPanel types={connectionTypes} workspaces={projects} onClose={() => setAdding(false)} onCreated={(created) => {
          setAdding(false);
          void load();
          if (created) select(created.id);
        }} />
      ) : null}
    </section>
  );
}
