import { AdminActionsHeader } from "../AdminActionsHeader";
import { useState } from "react";

import { text as t, useLocale } from "../../../i18n/index";
import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { EmptyLine } from "../../../layout/EmptyLine";
import { accessCause, accessFixForRow } from "./identityPresentation";
import type { AdminEffectiveAccessRow } from "./identityTypes";

import "./identityPages.css";

type AccessScope = "all" | "attention";

function matches(row: AdminEffectiveAccessRow, query: string): boolean {
  const wanted = query.trim().toLowerCase();
  return !wanted || [row.user.username, row.user.display_name, row.user.email].some((value) => (value || "").toLowerCase().includes(wanted));
}

type AdminEffectiveAccessPanelProps = {
  rows: AdminEffectiveAccessRow[];
  loading: boolean;
  error: string | null;
  onRefresh: () => void;
};

function CheckIcon() {
  return (
    <svg
      viewBox="0 0 20 20"
      aria-hidden="true"
      width="11"
      height="11"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M4.5 10.5 8.5 14.5 15.5 6" />
    </svg>
  );
}

function CrossIcon() {
  return (
    <svg
      viewBox="0 0 20 20"
      aria-hidden="true"
      width="10"
      height="10"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
    >
      <path d="M5.5 5.5 14.5 14.5M14.5 5.5 5.5 14.5" />
    </svg>
  );
}

export function AdminEffectiveAccessPanel({
  rows,
  loading,
  error,
  onRefresh,
}: AdminEffectiveAccessPanelProps) {
  const { openAdminTab } = useAdminNavigation();
  const [query, setQuery] = useState("");
  const [scope, setScope] = useState<AccessScope>("all");
  const locale = useLocale();
  const title = t(locale, "Access check", "Zugriffsprüfung");
  const shown = rows.filter((row) => matches(row, query) && (scope === "all" || accessCause(row) !== null));
  return (
    <div className="admin-users">
      <div className="admin-panel__section-header">
        <span>{error || (loading && !rows.length) ? title : `${title} (${shown.length}/${rows.length})`}</span>
        <button
          type="button"
          className="admin-panel__action-btn"
          onClick={onRefresh}
          disabled={loading}
        >
          {loading ? t(locale, "Refreshing...", "Wird aktualisiert…") : t(locale, "Refresh", "Aktualisieren")}
        </button>
      </div>

      {error ? (
        // Rows of an earlier check would read as today's answer, so none is shown.
        <EmptyLine text={t(locale, `Access unknown. The check could not be read: ${error}`,
          `Zugriff unbekannt. Die Prüfung konnte nicht gelesen werden: ${error}`)}
          action={{ label: t(locale, "Try again", "Erneut versuchen"), onClick: onRefresh }} testId="access-unknown" />
      ) : loading && !rows.length ? (
        <p className="ds-empty" role="status">{t(locale, "Checking access…", "Zugriff wird geprüft…")}</p>
      ) : (
        <>
          <section className="admin-users__toolbar">
            <input className="admin-users__toolbar-input" value={query} onChange={(event) => setQuery(event.target.value)}
              placeholder={t(locale, "Search people...", "Personen suchen…")} aria-label={t(locale, "Search people", "Personen suchen")} />
            <select className="admin-users__toolbar-select" value={scope} onChange={(event) => setScope(event.target.value as AccessScope)}
              aria-label={t(locale, "Filter access", "Zugriff filtern")}>
              <option value="all">{t(locale, "Everyone", "Alle Personen")}</option>
              <option value="attention">{t(locale, "Needs attention", "Prüfung erforderlich")}</option>
            </select>
          </section>
          <AccessTable rows={shown} filtered={rows.length > 0} onOpenTab={openAdminTab}
            onClear={() => {
              setQuery("");
              setScope("all");
            }} />
        </>
      )}
    </div>
  );
}

function AccessTable({ rows, filtered, onOpenTab, onClear }: {
  rows: AdminEffectiveAccessRow[];
  filtered: boolean;
  onOpenTab: ReturnType<typeof useAdminNavigation>["openAdminTab"];
  onClear: () => void;
}) {
  const locale = useLocale();
  if (!rows.length) {
    return <EmptyLine text={filtered ? t(locale, "Nobody matches these filters.", "Keine Person entspricht diesen Filtern.")
      : t(locale, "No user accounts to check.", "Keine Benutzerkonten zu prüfen.")}
      action={filtered ? { label: t(locale, "Clear filters", "Filter zurücksetzen"), onClick: onClear } : undefined} testId="access-empty" />;
  }
  return (
    <div className="admin-panel__table-wrap">
      <table className="admin-panel__table admin-users__stack-table">
        <thead>
          <tr>
            <th>{t(locale, "User", "Benutzer")}</th>
            <th>{t(locale, "Access", "Zugriff")}</th>
            <th>{t(locale, "Roles & groups", "Rollen und Gruppen")}</th>
            <th title={t(locale, "Assigned / visible workspaces", "Zugewiesene / sichtbare Workspaces")}>
              {t(locale, "Workspaces (assigned / visible)", "Workspaces (zugewiesen / sichtbar)")}
            </th>
            <AdminActionsHeader />
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <AccessRow key={row.user.id} row={row} onOpenTab={onOpenTab} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function AccessRow({
  row,
  onOpenTab,
}: {
  row: AdminEffectiveAccessRow;
  onOpenTab: ReturnType<typeof useAdminNavigation>["openAdminTab"];
}) {
  const locale = useLocale();
  const fix = accessFixForRow(row, locale);
  const cause = accessCause(row, locale);
  return (
    <tr
      className={row.user.is_active ? "" : "admin-panel__row--inactive"}
    >
      <AccessUserCell user={row.user} />
      {/* Chat and admin access stacked in one cell (fits a 1031 px window). */}
      <td className="admin-users__access-cell">
        <AccessBadge allowed={row.effective.can_use_chat} label="Chat" />
        <AccessBadge allowed={row.effective.can_open_admin_panel} label="Admin" />
        {cause ? <span className="admin-users__access-cause">{cause}</span> : null}
      </td>
      <td>
        <ChipList values={row.roles} empty={t(locale, "No role", "Keine Rolle")} />
        <ChipList values={row.groups} empty="—" />
      </td>
      <td className="admin-panel__cell--muted" data-label={t(locale, "Workspaces (assigned / visible)", "Workspaces (zugewiesen / sichtbar)")}>
        {row.effective.assigned_project_count} /{" "}
        {row.effective.visible_project_count}
        {row.assigned_projects.length ? (
          <details>
            <summary>{t(locale, "Assigned", "Zugewiesen")}</summary>
            <ul className="admin-users__access-workspaces">
              {row.assigned_projects.map((project) => <li key={project.id}>{project.name} · {project.role}</li>)}
            </ul>
          </details>
        ) : null}
      </td>
      <td>
        {fix ? (
          <button
            type="button"
            className="admin-users__table-action"
            onClick={() => onOpenTab(fix.tab)}
          >
            {fix.label}
          </button>
        ) : null}
      </td>
    </tr>
  );
}

function AccessUserCell({ user }: { user: AdminEffectiveAccessRow["user"] }) {
  const locale = useLocale();
  return (
    <td>
      <strong>{user.username}</strong>
      <br />
      <span
        className="admin-panel__cell--muted"
        style={{ fontSize: "var(--ds-text-xs)" }}
      >
        {user.email}
      </span>
      <br />
      <span
        className={`admin-panel__badge ${user.is_active ? "admin-panel__badge--active" : "admin-panel__badge--inactive"}`}
      >
        {user.is_active ? t(locale, "Active", "Aktiv") : t(locale, "Inactive", "Inaktiv")}
      </span>
    </td>
  );
}

function AccessBadge({ allowed, label }: { allowed: boolean; label: string }) {
  const locale = useLocale();
  return (
    <span
      className={`admin-panel__badge ${allowed ? "admin-panel__badge--active" : "admin-panel__badge--inactive"}`}
    >
      {allowed ? <CheckIcon /> : <CrossIcon />}{" "}
      {label} {allowed ? t(locale, "allowed", "erlaubt") : t(locale, "blocked", "gesperrt")}
    </span>
  );
}

function ChipList({ values, empty }: { values: string[]; empty: string }) {
  return (
    <div className="admin-users__permission-list">
      {values.length ? (
        values.map((value) => (
          <span key={value} className="admin-users__role-chip">
            {value}
          </span>
        ))
      ) : (
        <span className="admin-panel__cell--muted">{empty}</span>
      )}
    </div>
  );
}
