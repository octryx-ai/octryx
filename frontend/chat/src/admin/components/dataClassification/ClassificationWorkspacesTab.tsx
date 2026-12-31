import { LevelTag } from "../../../features/settingsKit/SettingsKit";
import { text as t, useLocale, type Locale } from "../../../i18n/index";

export type ClassifiedWorkspace = { id: string; name: string; level: string | null; source: string; overrides?: Record<string, unknown> };

function sourceText(source: string, locale: Locale): string {
  if (source === "workspace") return t(locale, "Own", "Eigene");
  if (source === "instance_default") return t(locale, "Default", "Standard");
  return source === "unset" ? "–" : source;
}

// Each Workspace's level and where it came from. A Workspace without a level gets the published
// level for new Workspaces with one click (its own level, written through the Workspace classification route).
export function ClassificationWorkspacesTab({ workspaces, levelLabel, levelColor, publishedDefault, editable, busy, onApply,
  overrideChips, onEdit }: {
  workspaces: ClassifiedWorkspace[] | null;
  levelLabel: (key: string) => string;
  levelColor: (key: string) => string | null;
  publishedDefault: string | null;
  editable: boolean;
  busy: boolean;
  onApply: (workspaceId: string) => void;
  overrideChips: (workspace: ClassifiedWorkspace) => string[];
  onEdit: (workspace: ClassifiedWorkspace) => void;
}) {
  const locale = useLocale();
  const heads = { workspace: t(locale, "Workspace", "Arbeitsbereich"), level: t(locale, "Level", "Stufe"), source: t(locale, "Source", "Herkunft") };
  return (
    <div className="sk-page">
      <p className="sk-hint">{t(locale, "A Workspace has one level. Overrides can only make a rule ",
        "Ein Arbeitsbereich hat eine Stufe. Abweichungen können eine Regel nur ")}<b>{t(locale, "stricter", "strenger")}</b>{t(locale, " than its level.", " machen als seine Stufe.")}</p>
      <table className="admin-panel__table sk-cards" data-testid="classification-workspaces">
        <thead><tr><th>{heads.workspace}</th><th>{heads.level}</th><th>{heads.source}</th><th>{t(locale, "Stricter overrides", "Strengere Abweichungen")}</th><th /></tr></thead>
        <tbody>
          {workspaces === null ? <tr><td colSpan={5} className="admin-panel__cell--muted">{t(locale, "Loading…", "Wird geladen…")}</td></tr>
            : workspaces.length === 0 ? <tr><td colSpan={5} className="admin-panel__cell--muted">{t(locale, "No active Workspace.", "Kein aktiver Arbeitsbereich.")}</td></tr>
              : workspaces.map((workspace) => (
                <tr key={workspace.id}>
                  <td data-label={heads.workspace}>{workspace.name}</td>
                  <td data-label={heads.level}>
                    {workspace.level ? <LevelTag label={levelLabel(workspace.level)} color={levelColor(workspace.level)} />
                      : <span className="work-badge work-badge--danger">{t(locale, "No level", "Keine Stufe")}</span>}
                  </td>
                  <td data-label={heads.source}>{sourceText(workspace.source, locale)}</td>
                  <td data-label={t(locale, "Overrides", "Abweichungen")}>
                    {overrideChips(workspace).length
                      ? <span className="sk-chips">{overrideChips(workspace).map((chip) => <span key={chip} className="admin-policy-chip admin-policy-chip--secondary">{chip}</span>)}</span>
                      : <span className="admin-panel__cell--muted">–</span>}
                  </td>
                  <td>
                    {workspace.level && editable ? (
                      <button type="button" className="admin-panel__action-btn" data-testid={`classification-edit-${workspace.id}`}
                        onClick={() => onEdit(workspace)}>{t(locale, "Edit", "Bearbeiten")}</button>
                    ) : null}
                    {!workspace.level && editable && publishedDefault ? (
                      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={busy}
                        data-testid={`classification-apply-${workspace.id}`} onClick={() => onApply(workspace.id)}>
                        {t(locale, `Apply ${levelLabel(publishedDefault)}`, `${levelLabel(publishedDefault)} anwenden`)}
                      </button>
                    ) : null}
                  </td>
                </tr>
              ))}
        </tbody>
      </table>
    </div>
  );
}
