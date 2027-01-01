import { text as t, useLocale } from "../../i18n/index";
// History table of Backup & restore: every backup and restore with when, what, Workspace, who and result.
import { AdminActionsHeader } from "./AdminActionsHeader";
import type { HistoryEntry } from "./backupRestoreModel";
import { DATA } from "./backupRestoreJobTypes";
import { formatDateTime } from "../../features/format/dateTime";
import { EmptyLine } from "../../layout/EmptyLine";

// `failed`: the last read failed. Rows already read stay, and without any the history is unknown, not empty.
export function BackupHistoryTable({ history, failed, onRetry }: { history: HistoryEntry[] | null; failed: boolean; onRetry: () => void }) {
  const locale = useLocale();
  const title = t(locale, "History", "Verlauf");
  return (
  <section className="admin-panel__card" aria-label={title}>
    <div className="admin-panel__section-header"><span>{title}</span></div>
    {failed ? <EmptyLine text={t(locale, "The history could not be read.", "Der Verlauf konnte nicht geladen werden.")} action={{ label: t(locale, "Try again", "Erneut versuchen"), onClick: onRetry }} testId="backup-history-error" /> : null}
    {failed && history === null ? null : (
    <table className="admin-panel__table sk-cards" data-testid="backup-history">
      <thead><tr><th>{t(locale, "When", "Zeitpunkt")}</th><th>{t(locale, "What", "Vorgang")}</th><th>Workspace</th><th>{t(locale, "Who", "Person")}</th><th>{t(locale, "Result", "Ergebnis")}</th><AdminActionsHeader /></tr></thead>
      <tbody>
        {history === null ? <tr><td colSpan={6} className="admin-panel__cell--muted">{t(locale, "Loading…", "Wird geladen…")}</td></tr>
          : history.length === 0 ? <tr><td colSpan={6} className="admin-panel__cell--muted">{t(locale, "No backup or restore yet.", "Noch keine Sicherung oder Wiederherstellung.")}</td></tr>
            : history.map((entry) => (
              <tr key={`${entry.kind}-${entry.id}`}>
                <td data-label={t(locale, "When", "Zeitpunkt")}>{entry.at ? formatDateTime(entry.at) : "–"}</td>
                <td data-label={t(locale, "What", "Vorgang")}>{entry.kind === "backup" ? t(locale, "Backup", "Sicherung") : t(locale, "Restore", "Wiederherstellung")}</td>
                <td data-label="Workspace">{entry.workspace || "–"}</td>
                <td data-label={t(locale, "Who", "Person")}>{entry.by || "–"}</td>
                <td data-label={t(locale, "Result", "Ergebnis")}>{entry.result}</td>
                <td>
                  {entry.downloadable ? (
                    <a className="admin-panel__action-btn" href={`${DATA}/exports/${encodeURIComponent(entry.id)}/download`}>{t(locale, "Download", "Herunterladen")}</a>
                  ) : null}
                </td>
              </tr>
            ))}
      </tbody>
    </table>
    )}
  </section>
  );
}
