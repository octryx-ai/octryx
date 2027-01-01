import { AdminActionsHeader } from "../AdminActionsHeader";
import { useState } from "react";

import { text as t, useLocale } from "../../../i18n/index";
import type { WorkspaceRow } from "./commandSafetyModel";

type ModeFilter = "" | WorkspaceRow["mode"];

// The Workspaces, the ones with values of their own first. An inheriting Workspace has no differences to show.
export function CommandWorkspaces({ workspaces, onEdit }: { workspaces: WorkspaceRow[]; onEdit: (workspace: WorkspaceRow) => void }) {
  const locale = useLocale();
  const [filter, setFilter] = useState<ModeFilter>("");
  const overriding = workspaces.filter((row) => row.mode === "override");
  const inheriting = workspaces.filter((row) => row.mode === "inherit");
  const rows = [...overriding, ...inheriting].filter((row) => !filter || row.mode === filter);
  const title = t(locale, "Workspace overrides", "Abweichungen je Arbeitsbereich");
  const heads = { workspace: t(locale, "Workspace", "Arbeitsbereich"), setting: t(locale, "Setting", "Einstellung"), difference: t(locale, "Difference", "Abweichung") };
  return (
    <section className="admin-panel__card" aria-label={title}>
      <div className="admin-panel__section-header"><span>{title}</span></div>
      {(overriding.length && inheriting.length) || filter ? (
        <div className="sk-row">
          <select className="admin-users__toolbar-select" aria-label={t(locale, "Workspace setting", "Einstellung des Arbeitsbereichs")} value={filter} data-testid="command-override-filter"
            onChange={(event) => setFilter(event.target.value as ModeFilter)}>
            <option value="">{t(locale, "All Workspaces", "Alle Arbeitsbereiche")} ({workspaces.length})</option>
            <option value="override">{t(locale, "Overridden", "Eigene Werte")} ({overriding.length})</option>
            <option value="inherit">{t(locale, "Inherits", "Übernimmt Plattform")} ({inheriting.length})</option>
          </select>
          <span className="sk-muted" role="status" data-testid="command-workspace-count">{t(locale, `${rows.length} of ${workspaces.length} Workspaces`,
            `${rows.length} von ${workspaces.length} Arbeitsbereichen`)}</span>
        </div>
      ) : null}
      <table className="admin-panel__table sk-cards" data-testid="command-workspaces">
        <thead><tr><th>{heads.workspace}</th><th>{heads.setting}</th><th>{heads.difference}</th><AdminActionsHeader /></tr></thead>
        <tbody>
          {workspaces.length === 0 ? <tr><td colSpan={4} className="admin-panel__cell--muted">{t(locale, "No active Workspace.", "Kein aktiver Arbeitsbereich.")}</td></tr> : null}
          {workspaces.length > 0 && rows.length === 0 ? <tr><td colSpan={4} className="admin-panel__cell--muted">{t(locale, "No Workspace matches the filter.",
            "Kein Arbeitsbereich passt zum Filter.")}</td></tr> : null}
          {rows.map((workspace) => {
            const differences = workspace.mode === "override" ? workspace.differences : [];
            return (
              <tr key={workspace.id}>
                <td data-label={heads.workspace}>{workspace.name}</td>
                <td data-label={heads.setting}>
                  <span className={`work-badge ${workspace.mode === "override" ? "work-badge--attention" : "work-badge--neutral"}`}>
                    {workspace.mode === "override" ? t(locale, "Override", "Eigene Werte") : t(locale, "Inherit", "Übernimmt Plattform")}
                  </span>
                </td>
                <td data-label={heads.difference} className={differences.length ? "" : "admin-panel__cell--muted"}>{differences.join(" · ") || "–"}</td>
                <td>
                  <button type="button" className="admin-panel__action-btn" data-testid={`command-workspace-${workspace.id}`}
                    onClick={() => onEdit(workspace)}>{t(locale, "Edit", "Bearbeiten")}</button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}
