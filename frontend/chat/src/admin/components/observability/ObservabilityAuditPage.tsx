import { useOpsText, currentText } from "./opsText";
import { useCallback, useState } from "react";

import type { ReadJsonFn } from "../../hooks/useAdminTabLoader.types";
import { SettingsDrawer } from "../../../features/projectsTab/SettingsDrawer";
import { auditCategoryLabel, auditChangeLabel, auditDiffLines, auditObjectParts, auditQuery, type AuditItem, type AuditPage } from "./auditModel";
import { formatTime, readErrorMessage } from "./obFormat";
import { Badge, Segmented, type ProjectOption } from "./obUi";
import { listClass, openRowProps } from "./obRows";
import { ListTotal, LoadProblem, ResetFilters } from "./obList";
import { Pager } from "./obPager";
import { useOpsView } from "./obView";
import { useObLoad, usePageInRange } from "./useObLoad";
import "./observability.css";
import { checkedTime as formatDateTime } from "./obFormat";

type Props = { projects: ProjectOption[]; readJson: ReadJsonFn };

const AUDIT_VIEW = { category: "", query: "", windowDays: 30, page: 1 };


// Observability → Audit log: administrative changes only. Runtime decisions are in Decisions.
export function ObservabilityAuditPage({ readJson }: Props) {
  const t = useOpsText();
  const WINDOWS = [
    { value: 7, label: t("7 d", "7 T.") },
    { value: 30, label: t("30 d", "30 T.") },
    { value: 90, label: t("90 d", "90 T.") },
  ];
  const { view, change, reset, filtered } = useOpsView("audit", AUDIT_VIEW);
  const list = useObLoad<AuditPage>(readJson, `/api/v1/observability/audit?${auditQuery(view)}`,
    t("The audit log could not be loaded.", "Das Auditprotokoll konnte nicht geladen werden."), view.query ? 250 : 0);
  const setPage = useCallback((page: number) => change({ page }), [change]);
  const pages = usePageInRange(list, view.page, setPage);
  const [open, setOpen] = useState<AuditItem | null>(null);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);
  const { data, current, error, loading, reload } = list;
  // The chosen category stays selectable while its list is loading or failed.
  const categories = Array.from(new Set(["", ...(data?.categories ?? []), view.category]));

  const exportCsv = async () => {
    setExporting(true);
    setExportError(await exportAuditCsv(auditQuery({ ...view, page: 1 })));
    setExporting(false);
  };

  return (
    <div className="ob-page" data-testid="observability-audit">
      <div className="ob-toolbar ob-toolbar--filters">
        <input className="admin-users__toolbar-input" type="search" aria-label={t("Search audit log", "Auditprotokoll durchsuchen")}
          placeholder={t("Search actor or object", "Akteur oder Objekt suchen")} value={view.query} onChange={(event) => change({ query: event.target.value })} />
        <Segmented label={t("Category", "Kategorie")} value={view.category} onChange={(category) => change({ category })}
          options={categories.map((item) => ({ value: item, label: item ? auditCategoryLabel(item) : t("All", "Alle") }))} />
        <Segmented label={t("Window", "Zeitraum")} options={WINDOWS} value={view.windowDays} onChange={(windowDays) => change({ windowDays })} />
        <ResetFilters shown={filtered && Boolean(data?.items.length)} onReset={reset} />
        <button type="button" className="admin-panel__action-btn ob-toolbar__end" disabled={exporting}
          title={t("Every change that matches the filters, as CSV", "Alle gefilterten Änderungen als CSV")} onClick={() => void exportCsv()}>{exporting ? t("Exporting…", "Export läuft…") : t("Export", "Exportieren")}</button>
      </div>
      {exportError ? <LoadProblem text={exportError} action={t("Export again", "Erneut exportieren")} busy={exporting} onRetry={() => void exportCsv()} /> : null}
      {error ? <LoadProblem text={error} busy={loading} onRetry={() => void reload()} /> : null}
      <table className={listClass(current)} aria-label={t("Administrative changes", "Administrative Änderungen")} aria-busy={!current}>
        <thead><tr><th>{t("Time", "Zeit")}</th><th>{t("Actor", "Akteur")}</th><th>{t("Change", "Änderung")}</th><th>{t("Object", "Objekt")}</th><th>{t("Category", "Kategorie")}</th></tr></thead>
        <tbody>
          {(data?.items ?? []).map((item) => <AuditRow key={item.id} item={item} onOpen={() => setOpen(item)} />)}
          {data && current && !data.items.length ? (
            <tr><td colSpan={5} className="admin-panel__cell--muted ob-empty">
              {t("No administrative changes match in this window.", "Keine passenden administrativen Änderungen in diesem Zeitraum.")} <ResetFilters shown={filtered} onReset={reset} />
            </td></tr>
          ) : null}
        </tbody>
      </table>
      <div className="ob-between">
        <ListTotal list={list}
          text={data ? `${data.total} ${data.total === 1 ? t("change", "Änderung") : t("changes", "Änderungen")} ${t("in the last", "in den letzten")} ${data.window_days} ${t("days", "Tagen")}${filtered ? t(" · filtered", " · gefiltert") : ""}` : ""} />
        <Pager page={view.page} pages={pages} onPage={setPage} />
      </div>
      {open ? <AuditDrawer item={open} onClose={() => setOpen(null)} /> : null}
    </div>
  );
}

// The CSV of the filtered log, downloaded as audit-log.csv; answers the problem, or null.
async function exportAuditCsv(search: string): Promise<string | null> {
  try {
    const response = await fetch(`/api/v1/observability/audit/export?${search}`,
      { method: "POST", credentials: "same-origin" });
    if (!response.ok) throw new Error(`${currentText("Export failed", "Export fehlgeschlagen")} (${response.status})`);
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = "audit-log.csv";
    link.click();
    URL.revokeObjectURL(url);
    return null;
  } catch (exportError) {
    return readErrorMessage(exportError, currentText("The export failed.", "Der Export ist fehlgeschlagen."));
  }
}

function AuditRow({ item, onOpen }: { item: AuditItem; onOpen: () => void }) {
  const t = useOpsText();
  return (
    <tr {...openRowProps(item.id, onOpen)}>
      <td data-label={t("Time", "Zeit")} className="ob-nowrap">{formatTime(item.time)}</td>
      <td data-label={t("Actor", "Akteur")}>{item.actor}</td>
      <td data-label={t("Change", "Änderung")}><AuditChange change={item.change} details={item.details} /></td>
      <td data-label={t("Object", "Objekt")}><AuditObject object={item.object} /></td>
      <td data-label={t("Category", "Kategorie")}><Badge tone="neutral">{auditCategoryLabel(item.category)}</Badge></td>
    </tr>
  );
}

function AuditDrawer({ item: open, onClose }: { item: AuditItem; onClose: () => void }) {
  const t = useOpsText();
  return (
    <SettingsDrawer eyebrow={`Audit · ${formatTime(open.time)} · ${auditCategoryLabel(open.category)}`} title={`${open.actor} · ${auditChangeLabel(open.change, open.details)}`}
      size="detail" onClose={onClose}
      footer={<button type="button" className="admin-panel__action-btn" onClick={onClose}>{t("Close", "Schließen")}</button>}>
      <div className="ob-kv">
        <div><b>{t("Actor", "Akteur")}</b>{open.actor}</div>
        <div><b>{t("When", "Zeitpunkt")}</b>{open.time ? formatDateTime(open.time) : "–"}</div>
        <div><b>{t("From", "Von")}</b>{open.ip_address ?? "–"}</div>
        <div><b>{t("Category", "Kategorie")}</b>{auditCategoryLabel(open.category)}</div>
      </div>
      <section className="work-detail__section"><h3>{t("Object", "Objekt")}</h3><div>{open.object ?? "–"}</div></section>
      <section className="work-detail__section">
        <h3>{t("Change", "Änderung")}</h3>
        <pre className="ob-diff">
          {auditDiffLines(open.details, open.change).map((line, index) => (
            <span key={index} className={line.kind === "same" ? undefined : line.kind}>{line.text}{"\n"}</span>
          ))}
        </pre>
      </section>
    </SettingsDrawer>
  );
}

// A request line is shown as code; an event name reads as words with the raw name as its tooltip.
function AuditChange({ change, details }: { change: string; details: Record<string, unknown> }) {
  const label = auditChangeLabel(change, details);
  if (/^(GET|POST|PUT|PATCH|DELETE) \//.test(change)) return <code className="ob-mono ob-clip" title={change}>{change}</code>;
  return <span title={label === change ? undefined : change}>{label}</span>;
}

function AuditObject({ object }: { object: string | null }) {
  const parts = auditObjectParts(object);
  if (!parts) return <span className="ob-muted">–</span>;
  return (
    <span className="ob-object" title={parts.full}>
      {parts.kind}
      {parts.id ? <code className="ob-mono ob-muted">{parts.id}</code> : null}
    </span>
  );
}
