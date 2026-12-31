import { useCallback, useEffect, useState } from "react";

import { text as t, useLocale, type Locale } from "../../../i18n/index";
import { DataTable, type DataTableColumn } from "../../../layout/DataTable";
import { SegmentedTabs } from "../../../layout/SegmentedTabs";
import { StatusLabel } from "../../../layout/StatusLabel";
import { AdminHeaderActions } from "../../../features/navigation/AdminHeaderSlot";
import { RestApiAddPanel } from "./RestApiAddPanel";
import { RestApiDetailPanel, type RestDetailTab } from "./RestApiDetailPanel";
import { listDefinitions, type RestDefinitionListEntry } from "./restApisApi";
import { definitionRow, type DefinitionRow } from "./restOperationsModel";
import { restErrorView } from "./restErrorsModel";
import { FormError, Mono } from "../../../features/restApis/restApisParts";
import "../../../features/restApis/restApis.css";

import type { Workspace } from "./restWorkspace";
export type { Workspace } from "./restWorkspace";

type Filter = "all" | "attention";
type Open = { id: string; tab: RestDetailTab };

const countText = (value: number, one: string, many: string) => (value === 1 ? `1 ${one}` : `${value} ${many}`);
const needsAttention = (row: DefinitionRow) => row.connections === 0 || row.warnings > 0;

function definitionColumns(onAddConnection: (id: string) => void, locale: Locale): DataTableColumn<DefinitionRow>[] {
  return [
    {
      key: "name", header: "Name", grow: true, minWidth: "12rem",
      render: (row) => <span className="rst-name"><span className="rst-name__main">{row.name}</span></span>,
    },
    { key: "key", header: t(locale, "Key", "Schlüssel"), nowrap: true, render: (row) => <Mono>{row.key}</Mono> },
    { key: "source", header: t(locale, "Source", "Quelle"), nowrap: true, render: (row) => row.source },
    {
      key: "operations", header: t(locale, "Operations on", "Aktive Operationen"), nowrap: true, align: "end",
      render: (row) => `${row.enabled} ${t(locale, "of", "von")} ${row.total}`,
    },
    {
      key: "connections", header: t(locale, "Connections", "Verbindungen"), nowrap: true,
      render: (row) => (row.connections ? String(row.connections) : (
        <span className="rst-row">
          <StatusLabel label={t(locale, "Not callable", "Nicht aufrufbar")} tone="attention"
            title={t(locale, "No connection yet, so no agent can call this API.", "Noch keine Verbindung; kein Agent kann diese API aufrufen.")} />
          <button type="button" className="ds-link-button" onClick={(event) => { event.stopPropagation(); onAddConnection(row.id); }}
            data-testid={`rest-add-connection-${row.id}`}>{t(locale, "Add connection", "Verbindung hinzufügen")}</button>
        </span>
      )),
    },
    {
      key: "warnings", header: t(locale, "Warnings", "Warnungen"), nowrap: true,
      render: (row) => (row.warnings
        ? <StatusLabel label={countText(row.warnings, t(locale, "warning", "Warnung"), t(locale, "warnings", "Warnungen"))} tone="attention" />
        : <span className="rst-muted">{t(locale, "None", "Keine")}</span>),
    },
  ];
}

function RestApiTable({ all, shown, loading, selectedId, onOpen, onAdd }: {
  all: DefinitionRow[];
  shown: DefinitionRow[];
  loading: boolean;
  selectedId: string | null;
  onOpen: (id: string, tab?: RestDetailTab) => void;
  onAdd: () => void;
}) {
  const locale = useLocale();
  return (
    <DataTable<DefinitionRow>
      label="REST APIs"
      testId="rest-api-table"
      rows={shown}
      loading={loading}
      loadingLabel="REST APIs"
      rowKey={(row) => row.id}
      selectedKey={selectedId}
      onOpen={(row) => onOpen(row.id)}
      empty={all.length ? { text: t(locale, "Nothing needs attention.", "Kein Handlungsbedarf."), testId: "rest-empty" } : {
        text: t(locale, "Add a REST API: import its OpenAPI description or enter it by hand.",
          "Fügen Sie eine REST-API hinzu: Importieren Sie ihre OpenAPI-Beschreibung oder erfassen Sie sie von Hand."),
        action: { label: t(locale, "Add REST API", "REST-API hinzufügen"), onClick: onAdd },
        testId: "rest-empty",
      }}
      columns={definitionColumns((id) => onOpen(id, "connections"), locale)}
    />
  );
}

// Admin › Connections › REST APIs (backend): every REST API an admin added, with how many operations are on,
// its connections and its warnings. A row opens the API in a side panel; "Add REST API" imports or enters one.
export function RestApisPage({ projects }: { projects: Workspace[] }) {
  const locale = useLocale();
  const [rows, setRows] = useState<RestDefinitionListEntry[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<Open | null>(null);
  const [adding, setAdding] = useState(false);
  const [filter, setFilter] = useState<Filter>("all");

  // One request: the list carries the operation, connection and warning counts (backend).
  const load = useCallback(async () => {
    try {
      setRows(await listDefinitions());
      setError(null);
    } catch (failure) {
      setRows([]);
      setError(restErrorView(failure).text);
    }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const openAdd = () => { setOpen(null); setAdding(true); };
  const openApi = (id: string, tab: RestDetailTab = "operations") => { setAdding(false); setOpen({ id, tab }); };
  const closeApi = () => { setOpen(null); void load(); };
  const all = (rows ?? []).map((entry) => definitionRow(entry, locale));
  const attention = all.filter(needsAttention);

  return (
    <div className="rst-page" data-testid="rest-apis-page">
      <AdminHeaderActions>
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" onClick={openAdd}
          data-testid="rest-add">
          {t(locale, "Add REST API", "REST-API hinzufügen")}
        </button>
      </AdminHeaderActions>
      <FormError text={error} />
      {all.length ? (
        <SegmentedTabs label="Filter" size="small" idPrefix="rest-api-filter" testId="rest-api-filter" value={filter}
          onChange={(key) => setFilter(key as Filter)}
          tabs={[{ key: "all", label: t(locale, "All", "Alle"), count: all.length },
            { key: "attention", label: t(locale, "Needs attention", "Handlungsbedarf"), count: attention.length }]} />
      ) : null}
      {error && !all.length ? (
        <button type="button" className="admin-panel__action-btn connect-retry" onClick={() => void load()}>{t(locale, "Try again", "Erneut versuchen")}</button>
      ) : (
        <RestApiTable all={all} shown={filter === "attention" ? attention : all} loading={rows === null}
          selectedId={open?.id ?? null} onOpen={openApi} onAdd={openAdd} />
      )}
      {adding ? (
        <RestApiAddPanel onClose={() => setAdding(false)} onOpen={(id) => { openApi(id); void load(); }} />
      ) : null}
      {open ? (
        <RestApiDetailPanel key={`${open.id}:${open.tab}`} definitionId={open.id} initialTab={open.tab} workspaces={projects}
          onClose={closeApi} onDeleted={closeApi} />
      ) : null}
    </div>
  );
}
