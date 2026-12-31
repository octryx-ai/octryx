import { useCallback, useEffect, useRef, useState } from "react";

import { DataTable, type DataTableColumn } from "../../../layout/DataTable";
import { AdminHeaderActions } from "../../../features/navigation/AdminHeaderSlot";
import { listCalls, listDefinitions, loadDefinition, type RestCall, type RestDefinitionListEntry, type RestOperation } from "./restApisApi";
import { callTimeText, callUser, callWorkspace } from "./restCallLabels";
import { ScopeCell, StatusCell } from "./RestCallCells";
import { RestCallPanel } from "./RestCallPanel";
import { callsFilterFromSearch, callsQuery, durationText, filterCalls, operationOfTool } from "./restCallsModel";
import { callsErrorText } from "./restCallText";
import { currentText, useOpsText } from "../observability/opsText";
import { FormError, Mono } from "../../../features/restApis/restApisParts";
import "../../../features/restApis/restApis.css";

// Built by the page on each render, so the headers follow the language.
const callColumns = (): DataTableColumn<RestCall>[] => [
  {
    key: "time", header: currentText("Time and duration", "Zeit und Dauer"), nowrap: true,
    render: (call) => (
      <span className="rst-name">
        <span>{callTimeText(call.started_at)}</span>
        <span className="rst-muted">{durationText(call.duration_ms)}</span>
      </span>
    ),
  },
  {
    key: "user", header: currentText("User and Workspace", "Benutzer und Workspace"), nowrap: true,
    render: (call) => (
      <span className="rst-name">
        <span>{callUser(call)}</span>
        <span className="rst-muted">{callWorkspace(call)}</span>
      </span>
    ),
  },
  { key: "operation", header: "Operation", clip: "12rem", render: (call) => <Mono>{operationOfTool(call.tool_name)}</Mono> },
  { key: "status", header: "Status", minWidth: "13rem", render: (call) => <StatusCell call={call} /> },
  { key: "http", header: "HTTP", nowrap: true, align: "end", render: (call) => (call.http_status === null ? "" : String(call.http_status)) },
  {
    key: "records", header: currentText("Kept / dropped", "Behalten / verworfen"), nowrap: true, align: "end",
    render: (call) => (call.status === "succeeded" ? `${call.records} / ${call.dropped_out_of_scope}` : ""),
  },
  { key: "scope", header: currentText("Scope", "Datenbereich"), grow: true, minWidth: "12rem", render: (call) => <ScopeCell call={call} /> },
];

type CallsFilterValue = { definitionId: string; opId: string };

// The page's calls, filters, open call and the filters' choices; only the latest load may answer.
function useRestCallsState() {
  const [calls, setCalls] = useState<RestCall[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [writesOnly, setWritesOnly] = useState(false);
  // API and operation are filtered on the server (backend); a link from an API's detail opens with them set.
  const [filter, setFilter] = useState(() => callsFilterFromSearch(typeof window === "undefined" ? "" : window.location.search));
  const [apis, setApis] = useState<RestDefinitionListEntry[]>([]);
  const [operations, setOperations] = useState<RestOperation[]>([]);
  const [openId, setOpenId] = useState<string | null>(null);

  const latest = useRef(0);
  const load = useCallback(async () => {
    const ticket = ++latest.current;
    setError(null);
    try {
      const rows = await listCalls(callsQuery(filter));
      if (latest.current === ticket) setCalls(rows);
    } catch (failure) {
      if (latest.current !== ticket) return;
      setCalls([]);
      setError(callsErrorText(failure));
    }
  }, [filter]);
  const invalidate = useCallback(() => { latest.current++; }, []);
  useEffect(() => { void load(); return invalidate; }, [load, invalidate]);
  useEffect(() => { listDefinitions().then(setApis).catch(() => setApis([])); }, []);
  useEffect(() => {
    if (!filter.definitionId) { setOperations([]); return; }
    let active = true;
    loadDefinition(filter.definitionId).then(
      (definition) => { if (active) setOperations(definition.operations ?? []); },
      () => { if (active) setOperations([]); },
    );
    return () => { active = false; };
  }, [filter.definitionId]);

  const changeFilter = (next: CallsFilterValue) => {
    invalidate();
    if (next.definitionId !== filter.definitionId) setOperations([]);
    setOpenId(null);
    setCalls(null);
    setFilter(next);
  };
  const reload = () => { setCalls(null); void load(); };
  return { calls, error, writesOnly, setWritesOnly, filter, changeFilter, apis, operations, openId, setOpenId, reload };
}

// Admin › Connections › REST APIs › Calls: the latest audited calls (rest_api_call_runs), one row per call, from
// agents and from test calls alike. Every call runs as the connection's technical account; the scope column shows
// the role that allowed it and the limits Octryx applied.
export function RestApiCallsPage() {
  const t = useOpsText();
  const {
    calls, error, writesOnly, setWritesOnly, filter, changeFilter, apis, operations, openId, setOpenId, reload,
  } = useRestCallsState();
  const shown = filterCalls(calls ?? [], writesOnly);
  const openCall = shown.find((call) => call.id === openId) ?? null;
  const filtered = Boolean(filter.definitionId);

  return (
    <div className="rst-page" data-testid="rest-calls-page">
      <CallsFilters filter={filter} apis={apis} operations={operations} writesOnly={writesOnly} onWritesOnly={setWritesOnly}
        onFilter={changeFilter} onReload={reload} />
      <FormError text={error} />
      <DataTable<RestCall>
        label={t("REST API calls", "REST-API-Aufrufe")}
        testId="rest-calls-table"
        rows={shown}
        loading={calls === null}
        loadingLabel={t("calls", "Aufrufe")}
        rowKey={(call) => call.id}
        onOpen={(call) => setOpenId(call.id)}
        selectedKey={openCall?.id ?? null}
        empty={{
          text: writesOnly && calls?.length ? t("No write calls among the latest calls.", "Keine Schreibaufrufe unter den letzten Aufrufen.")
            : filtered ? t("No calls of this API or operation yet.", "Noch keine Aufrufe dieser API oder Operation.")
              : t("No REST API calls yet. Agents' calls and test calls appear here.", "Noch keine REST-API-Aufrufe. Aufrufe von Agenten und Testaufrufe erscheinen hier."),
          testId: "rest-calls-empty",
        }}
        columns={callColumns()}
      />
      <p className="rst-muted">{t("Every call runs as the connection's technical account; Octryx decides who may call it. Secrets and answers are never stored here.",
        "Jeder Aufruf läuft über das technische Konto der Verbindung. Octryx entscheidet, wer ihn ausführen darf. Geheimnisse und Antworten werden hier nie gespeichert.")}</p>
      {openCall ? <RestCallPanel call={openCall} onClose={() => setOpenId(null)} /> : null}
    </div>
  );
}

function CallsFilters({ filter, apis, operations, writesOnly, onWritesOnly, onFilter, onReload }: {
  filter: CallsFilterValue;
  apis: RestDefinitionListEntry[];
  operations: RestOperation[];
  writesOnly: boolean;
  onWritesOnly: (next: boolean) => void;
  onFilter: (next: CallsFilterValue) => void;
  onReload: () => void;
}) {
  const t = useOpsText();
  return (
    <AdminHeaderActions>
      <select className="admin-panel__input rst-filter-select" aria-label="API" value={filter.definitionId} data-testid="rest-calls-api"
        onChange={(event) => onFilter({ definitionId: event.target.value, opId: "" })}>
        <option value="">{t("All APIs", "Alle APIs")}</option>
        {apis.map((api) => <option key={api.id} value={api.id}>{api.name}</option>)}
      </select>
      <select className="admin-panel__input rst-filter-select" aria-label="Operation" value={filter.opId} disabled={!filter.definitionId}
        data-testid="rest-calls-operation" onChange={(event) => onFilter({ ...filter, opId: event.target.value })}>
        <option value="">{t("All operations", "Alle Operationen")}</option>
        {operations.map((op) => <option key={op.id} value={op.id}>{op.llm_name || op.op_key}</option>)}
      </select>
      <label className="admin-panel__checkbox rst-filter">
        <input type="checkbox" checked={writesOnly} onChange={(event) => onWritesOnly(event.target.checked)} data-testid="rest-calls-writes-only" />
        {t("Writes only", "Nur Schreibzugriffe")}
      </label>
      <button type="button" className="admin-panel__action-btn" onClick={onReload} data-testid="rest-calls-reload">
        {t("Reload", "Neu laden")}
      </button>
    </AdminHeaderActions>
  );
}
