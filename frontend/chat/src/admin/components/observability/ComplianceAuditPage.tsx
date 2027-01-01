import { useOpsText } from "./opsText";
import { useCallback, useEffect, useRef, useState } from "react";

import type { ReadJsonFn } from "../../hooks/useAdminTabLoader.types";
import { checkedTime as formatDateTime } from "./obFormat";
import { SettingsDrawer } from "../../../features/projectsTab/SettingsDrawer";
import {
  EMPTY_FILTERS, complianceQuery, detailEntries, eventTypeLabel, hiddenFieldsText, outcomeTone, resourceLabel,
  type ComplianceFilterOptions, type ComplianceFilters, type ComplianceRecord, type ComplianceRecordPage,
} from "./complianceAuditModel";
import { formatTime, readErrorMessage } from "./obFormat";
import { openRowProps } from "./obRows";
import { LoadProblem, ResetFilters } from "./obList";
import { Badge, WorkspaceSelect } from "./obUi";
import { useOpsView } from "./obView";
import "./observability.css";

const BASE = "/api/v1/admin/compliance-audit";

// The filter options and the paged records of the current filters, with the opened record.
function useComplianceRecords(readJson: ReadJsonFn, filters: ComplianceFilters) {
  const [options, setOptions] = useState<ComplianceFilterOptions | null>(null);
  const [records, setRecords] = useState<ComplianceRecord[] | null>(null);
  const [next, setNext] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // What failed: the page after `cursor`, so a retry never drops rows that are already loaded.
  const [problem, setProblem] = useState<{ text: string; cursor: string | null } | null>(null);
  const [open, setOpen] = useState<ComplianceRecord | null>(null);

  const loadOptions = useCallback(async () => {
    try {
      setOptions(await readJson<ComplianceFilterOptions>(`${BASE}/kinds`));
      setProblem(null);
    } catch (failure) {
      setProblem({ text: readErrorMessage(failure, ""), cursor: null });
    }
  }, [readJson]);
  useEffect(() => { void loadOptions(); }, [loadOptions]);

  // Every filter change starts a new generation; a response of an older one (a slow first page, a pending
  // "Load more") is dropped instead of replacing or extending the rows of the current filters.
  const generation = useRef(0);
  const fetchPage = useCallback(async (cursor: string | null) => {
    const mine = generation.current;
    setBusy(true);
    try {
      const page = await readJson<ComplianceRecordPage>(`${BASE}/records?${complianceQuery(filters, cursor)}`);
      if (mine !== generation.current) return;
      setRecords((current) => (cursor && current ? [...current, ...page.records] : page.records));
      setNext(page.next_cursor);
      setProblem(null);
    } catch (failure) {
      if (mine !== generation.current) return;
      setProblem({ text: readErrorMessage(failure, ""), cursor });
    } finally {
      if (mine === generation.current) setBusy(false);
    }
  }, [readJson, filters]);

  useEffect(() => {
    if (!options) return;
    generation.current += 1;
    setRecords(null);
    setNext(null);
    setOpen(null);
    setProblem(null);
    void fetchPage(null);
  }, [options, fetchPage]);

  const retry = () => { if (options) void fetchPage(problem?.cursor ?? null); else void loadOptions(); };

  return { options, records, next, busy, problem, open, setOpen, fetchPage, retry };
}

export function ComplianceAuditPage({ readJson }: { readJson: ReadJsonFn }) {
  const t = useOpsText();
  const { view: filters, change: update, reset, filtered } = useOpsView<ComplianceFilters>("compliance", EMPTY_FILTERS);
  const { options, records, next, busy, problem, open, setOpen, fetchPage, retry } = useComplianceRecords(readJson, filters);

  return (
    <div className="ob-page" data-testid="compliance-audit">
      <div className="ob-toolbar ob-toolbar--filters">
        <WorkspaceSelect projects={options?.workspaces ?? []} value={filters.workspaceId}
          onChange={(workspaceId) => update({ workspaceId })} />
        <select className="admin-users__toolbar-select" aria-label={t("Kind", "Art")} value={filters.eventType}
          onChange={(event) => update({ eventType: event.target.value })}>
          <option value="">{t("All kinds", "Alle Arten")}</option>
          {(options?.event_types ?? []).map((type) => <option key={type} value={type}>{eventTypeLabel(type)}</option>)}
        </select>
        <label className="ob-field">
          <span>{t("From", "Von")}</span>
          <input className="admin-users__toolbar-input" type="date" aria-label={t("From", "Von")} value={filters.from}
            max={filters.to || undefined} onChange={(event) => update({ from: event.target.value })} />
        </label>
        <label className="ob-field">
          <span>{t("To", "Bis")}</span>
          <input className="admin-users__toolbar-input" type="date" aria-label={t("To", "Bis")} value={filters.to}
            min={filters.from || undefined} onChange={(event) => update({ to: event.target.value })} />
        </label>
        <ResetFilters shown={filtered && Boolean(records?.length)} onReset={reset} />
      </div>
      {problem ? <LoadProblem text={problem.text || t("The compliance audit could not be loaded.", "Das Compliance-Protokoll konnte nicht geladen werden.")} busy={busy} onRetry={retry} /> : null}
      <table className="admin-panel__table ob-cards" aria-label={t("Compliance records", "Compliance-Einträge")}>
        <thead><tr><th>{t("Time", "Zeit")}</th><th>{t("Kind", "Art")}</th><th>{t("Outcome", "Ergebnis")}</th><th>Workspace</th><th>{t("Actor", "Akteur")}</th><th>{t("Resource", "Ressource")}</th></tr></thead>
        <tbody>
          {(records ?? []).map((record) => <RecordRow key={record.id} record={record} onOpen={() => setOpen(record)} />)}
          {records && !records.length ? (
            <tr><td colSpan={6} className="admin-panel__cell--muted ob-empty">
              {t("No compliance records match these filters.", "Keine Compliance-Einträge für diese Filter.")} <ResetFilters shown={filtered} onReset={reset} />
            </td></tr>
          ) : null}
          {records === null && !problem ? (
            <tr><td colSpan={6} className="admin-panel__cell--muted">{t("Loading records…", "Einträge werden geladen…")}</td></tr>
          ) : null}
        </tbody>
      </table>
      {records?.length ? (
        <div className="ob-between">
          <span className="ob-muted" role="status">{records.length} {t("records shown", "Einträge angezeigt")}{next ? t(", more are available", ", weitere verfügbar") : t(", all that match", ", alle Treffer")}</span>
          {next ? (
            <button type="button" className="admin-panel__action-btn" disabled={busy} data-testid="compliance-more"
              onClick={() => void fetchPage(next)}>{busy ? t("Loading…", "Wird geladen…") : t("Load more", "Mehr laden")}</button>
          ) : null}
        </div>
      ) : null}
      {open ? <RecordDrawer record={open} onClose={() => setOpen(null)} /> : null}
    </div>
  );
}

function RecordRow({ record, onOpen }: { record: ComplianceRecord; onOpen: () => void }) {
  const t = useOpsText();
  return (
    <tr {...openRowProps(record.id, onOpen)}>
      <td data-label={t("Time", "Zeit")} className="ob-nowrap">{formatTime(record.created_at)}</td>
      <td data-label={t("Kind", "Art")}>{eventTypeLabel(record.event_type)}</td>
      <td data-label={t("Outcome", "Ergebnis")}>{record.outcome ? <Badge tone={outcomeTone(record.outcome)}>{record.outcome}</Badge> : "–"}</td>
      <td data-label="Workspace">{record.workspace?.name ?? <span className="ob-muted">{t("Platform", "Plattform")}</span>}</td>
      <td data-label={t("Actor", "Akteur")}>{record.actor?.display_name ?? <span className="ob-muted">System</span>}</td>
      <td data-label={t("Resource", "Ressource")}><span className="ob-object">{record.resource_type}
        <span className="ob-muted ob-clip" title={resourceLabel(record)}>{resourceLabel(record)}</span></span></td>
    </tr>
  );
}

function RecordDrawer({ record, onClose }: { record: ComplianceRecord; onClose: () => void }) {
  const t = useOpsText();
  const details = detailEntries(record.details);
  const hidden = hiddenFieldsText(record.hidden_field_count);
  return (
    <SettingsDrawer eyebrow={`${t("Compliance audit", "Compliance-Protokoll")} · ${formatTime(record.created_at)}`}
      title={`${eventTypeLabel(record.event_type)} · ${resourceLabel(record)}`} size="detail" onClose={onClose}
      footer={<button type="button" className="admin-panel__action-btn" onClick={onClose}>{t("Close", "Schließen")}</button>}>
      <div className="ob-kv">
        <div><b>{t("When", "Zeitpunkt")}</b>{record.created_at ? formatDateTime(record.created_at) : "–"}</div>
        <div><b>{t("Outcome", "Ergebnis")}</b>{record.outcome ?? "–"}</div>
        <div><b>Workspace</b>{record.workspace?.name ?? t("Platform", "Plattform")}</div>
        <div><b>{t("Actor", "Akteur")}</b>{record.actor?.display_name ?? "System"}{record.actor_role ? ` (${record.actor_role})` : ""}</div>
        <div><b>{t("Resource", "Ressource")}</b>{record.resource_type}{record.resource_id ? ` · ${record.resource_id}` : ""}</div>
        <div><b>{t("Classification", "Klassifizierung")}</b>{record.classification_level ?? "–"}</div>
        <div><b>{t("Request", "Anfrage")}</b>{record.request_id ?? "–"}</div>
        <div><b>{t("Session", "Sitzung")}</b>{record.session_id ?? "–"}</div>
      </div>
      <section className="work-detail__section">
        <h3>Details</h3>
        {details.length ? (
          <div className="ob-kv" data-testid="compliance-details">
            {details.map((entry) => (
              <div key={entry.key}><b>{entry.key}</b><code className="ob-mono">{entry.value}</code></div>
            ))}
          </div>
        ) : null}
        {hidden ? <p className="ob-muted" data-testid="compliance-hidden">{hidden}</p> : null}
        {!details.length && !hidden ? <p className="ob-muted">{t("No details recorded.", "Keine Details erfasst.")}</p> : null}
      </section>
    </SettingsDrawer>
  );
}
