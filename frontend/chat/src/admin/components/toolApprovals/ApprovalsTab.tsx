import { AdminActionsHeader } from "../AdminActionsHeader";
import { useState } from "react";

import { text as t, useLocale } from "../../../i18n/index";
import type { ToolApprovals, WorkspaceApproval } from "./toolApprovalsModel";
import { asksForSomething, emptyRuleText, policySummary, riskLabel, toolLabel, unattendedWarning, workspaceSummary } from "./toolApprovalsModel";

export type Editing = { kind: "default" } | { kind: "workspace"; row: WorkspaceApproval };
type ModeFilter = "" | WorkspaceApproval["mode"];

// The values as chips; an empty list says what that means instead of showing a dash.
function Chips({ values, empty, tone = "secondary" }: { values: string[]; empty: string; tone?: string }) {
  return values.length ? (
    <span className="sk-chips">{values.map((value) => <span key={value} className={tone ? `admin-policy-chip admin-policy-chip--${tone}` : "admin-policy-chip"}>{value}</span>)}</span>
  ) : <span className="admin-panel__cell--muted">{empty}</span>;
}

// What the Workspaces take over from the default, and which calls ask whatever the default says.
function DefaultInheritance({ data }: { data: ToolApprovals }) {
  const locale = useLocale();
  const adding = data.workspaces.filter((row) => row.mode === "add").length;
  const inheriting = data.workspaces.length - adding;
  return (
    <p className="sk-hint" data-testid="approval-default-inheritance">
      {asksForSomething(data.defaults)
        ? t(locale, `Every Workspace inherits this: approval for ${policySummary(data.defaults)}.`, `Jeder Arbeitsbereich erbt dies: Freigabe für ${policySummary(data.defaults, "de")}.`)
        : t(locale, "Every Workspace inherits this: no approval because of a tool's risk or name.", "Jeder Arbeitsbereich erbt dies: keine Freigabe wegen Risiko oder Name eines Werkzeugs.")}{" "}
      {data.workspaces.length
        ? t(locale, `${inheriting} inherit it unchanged, ${adding} add rules.`, `Unverändert geerbt: ${inheriting}, mit eigenen Regeln: ${adding}.`) : null}{" "}
      {t(locale, "Messages to people outside the session always ask, whatever this rule says.",
        "Nachrichten an Personen außerhalb der Sitzung fragen immer, unabhängig von dieser Regel.")}
    </p>
  );
}

// The platform default, then the Workspaces; the ones that add rules of their own stand first.
export function ApprovalsTab({ data, onEdit }: { data: ToolApprovals; onEdit: (editing: Editing) => void }) {
  const locale = useLocale();
  const { defaults } = data;
  const title = t(locale, "Platform default", "Plattformstandard");
  return (
    <div className="sk-page">
      <section className="admin-panel__card" aria-label={title}>
        <div className="admin-panel__section-header">
          <span>{title}</span>
          <button type="button" className="admin-panel__action-btn" data-testid="approval-edit-default"
            onClick={() => onEdit({ kind: "default" })}>{t(locale, "Edit", "Bearbeiten")}</button>
        </div>
        <DefaultInheritance data={data} />
        <dl className="work-detail__kv" data-testid="approval-default">
          <dt>{t(locale, "Risk", "Risiko")}</dt>
          <dd><Chips values={defaults.require_for_risks.map((risk) => riskLabel(risk, locale))} empty={emptyRuleText("require_for_risks", locale)} tone="" /></dd>
          <dt>{t(locale, "Always", "Immer")}</dt>
          <dd><Chips values={defaults.require_for_tools.map(toolLabel)} empty={emptyRuleText("require_for_tools", locale)} /></dd>
          <dt>{t(locale, "Never", "Nie")}</dt>
          <dd><Chips values={defaults.exempt_tools.map(toolLabel)} empty={emptyRuleText("exempt_tools", locale)} /></dd>
          <dt>{t(locale, "Unattended", "Unbeaufsichtigt")}</dt>
          <dd data-testid="approval-default-unattended"><Chips values={defaults.unattended_allowed_tools.map(toolLabel)} empty={emptyRuleText("unattended_allowed_tools", locale)} /></dd>
        </dl>
        {defaults.unattended_allowed_tools.length ? <p className="sk-warn" role="note">{unattendedWarning(locale)}</p> : null}
      </section>
      <WorkspaceApprovals data={data} onEdit={onEdit} />
    </div>
  );
}

function WorkspaceApprovals({ data, onEdit }: { data: ToolApprovals; onEdit: (editing: Editing) => void }) {
  const locale = useLocale();
  const [filter, setFilter] = useState<ModeFilter>("");
  const adding = data.workspaces.filter((row) => row.mode === "add");
  const inheriting = data.workspaces.filter((row) => row.mode === "inherit");
  const rows = [...adding, ...inheriting].filter((row) => !filter || row.mode === filter);
  const total = data.workspaces.length;
  const heads = { workspace: t(locale, "Workspace", "Arbeitsbereich"), approvals: t(locale, "Approvals", "Freigaben"), summary: t(locale, "Summary", "Zusammenfassung") };
  return (
    <>
      {(adding.length && inheriting.length) || filter ? (
        <div className="sk-row">
          <select className="admin-users__toolbar-select" aria-label={t(locale, "Workspace approvals", "Freigaben der Arbeitsbereiche")} value={filter} data-testid="approval-filter"
            onChange={(event) => setFilter(event.target.value as ModeFilter)}>
            <option value="">{t(locale, "All Workspaces", "Alle Arbeitsbereiche")} ({total})</option>
            <option value="add">{t(locale, "Adds rules", "Ergänzt Regeln")} ({adding.length})</option>
            <option value="inherit">{t(locale, "Inherits", "Erbt")} ({inheriting.length})</option>
          </select>
          <span className="sk-muted" role="status" data-testid="approval-count">{t(locale, `${rows.length} of ${total} Workspaces`, `${rows.length} von ${total} Arbeitsbereichen`)}</span>
        </div>
      ) : null}
      <table className="admin-panel__table sk-cards" data-testid="approval-workspaces">
        <thead><tr><th>{heads.workspace}</th><th>{heads.approvals}</th><th>{heads.summary}</th><AdminActionsHeader /></tr></thead>
        <tbody>
          {total === 0 ? <tr><td colSpan={4} className="admin-panel__cell--muted">{t(locale, "No active Workspace.", "Kein aktiver Arbeitsbereich.")}</td></tr> : null}
          {total > 0 && rows.length === 0 ? <tr><td colSpan={4} className="admin-panel__cell--muted">{t(locale, "No Workspace matches the filter.", "Kein Arbeitsbereich passt zum Filter.")}</td></tr> : null}
          {rows.map((row) => (
            <tr key={row.id}>
              <td data-label={heads.workspace}>{row.name}</td>
              <td data-label={heads.approvals}>
                {row.mode === "inherit" ? <span className="work-badge work-badge--neutral">{t(locale, "Inherit", "Erbt")}</span>
                  : <span className="work-badge work-badge--attention">{t(locale, "Adds rules", "Ergänzt Regeln")}</span>}
              </td>
              <td data-label={heads.summary}>
                {workspaceSummary(row, locale)}
                <div className="sk-muted">
                  {t(locale, "Inherited", "Geerbt")}: {policySummary(data.defaults, locale)}
                  {row.mode === "add" ? ` · ${t(locale, "Own", "Eigene")}: ${policySummary(row.own, locale)}` : null}
                </div>
              </td>
              <td>
                <button type="button" className="admin-panel__action-btn" data-testid={`approval-edit-${row.id}`}
                  onClick={() => onEdit({ kind: "workspace", row })}>{t(locale, "Edit", "Bearbeiten")}</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
