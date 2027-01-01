import { text as t, useLocale } from "../../i18n/index";
import type { ReadJsonFn } from "../hooks/useAdminTabLoader.types";
import { BackupHistoryTable } from "./BackupHistoryTable";
import { DATA, type ProjectOption } from "./backupRestoreJobTypes";
import { WorkspaceSelect } from "./BackupWorkspaceSelect";
import { RestoreBackupCard } from "./RestoreBackupCard";
import { RestoreConfirmDialog } from "./RestoreConfirmDialog";
import { useBackupRestore } from "./useBackupRestore";
import { useRestoreCard, type BackupRestorePage } from "./useRestoreCard";
import "../../features/settingsKit/settingsKit.css";

import "./backupRestore.css";

type AdminBackupRestoreTabProps = {
  projects: ProjectOption[];
  readJson: ReadJsonFn;
};

function formatBytes(value?: number | null) {
  if (!value) return "0 KB";
  if (value < 1024 * 1024) return `${Math.max(1, Math.round(value / 1024))} KB`;
  return `${(value / 1024 / 1024).toFixed(1)} MB`;
}

// Settings → Organization → Backup & restore: back up and restore one Workspace, the history of
// backups and restores with who and when, and the platform-wide skills restored only on request.
export function AdminBackupRestoreTab({
  projects,
  readJson,
}: AdminBackupRestoreTabProps) {
  const locale = useLocale();
  const page = useBackupRestore(projects, readJson);
  const { error } = page;

  return (
    <div className="backup-restore">
      <div className="admin-panel__section-header">
        <span>{t(locale, "Backup & restore", "Sichern und wiederherstellen")}</span>
      </div>

      {error ? <div className="admin-panel__error" role="alert">{error}</div> : null}

      <div className="backup-restore__grid">
        <CreateBackupCard page={page} projects={projects} />
        <RestoreCard page={page} projects={projects} />
      </div>

      <BackupHistoryTable history={page.history} failed={page.historyFailed} onRetry={() => void page.loadHistory()} />
    </div>
  );
}

function CreateBackupCard({ page, projects }: { page: BackupRestorePage; projects: ProjectOption[] }) {
  const locale = useLocale();
  const create = t(locale, "Create backup", "Sicherung erstellen");
  const { backupProjectId, setBackupProjectId, createBackup, busy, exportJob, selectedBackupProjectName } = page;
  return (
    <section className="backup-restore__card" aria-label={create}>
      <h2>{create}</h2>
      <WorkspaceSelect
        label="Workspace"
        value={backupProjectId}
        projects={projects}
        onChange={setBackupProjectId}
        disabled={busy || undefined}
      />
      <div className="backup-restore__actions">
        <button
          type="button"
          className="admin-panel__action-btn admin-panel__action-btn--primary"
          onClick={() => void createBackup()}
          disabled={busy || !backupProjectId}
        >
          {create}
        </button>
      </div>
      {exportJob ? (
        <div className="admin-panel__note">
          <strong>{selectedBackupProjectName}</strong>{t(locale, " backup is ", " · Sicherungsstatus: ")}{exportJob.status}.
          {exportJob.file_size_bytes ? t(locale, ` Size: ${formatBytes(exportJob.file_size_bytes)}.`, ` Größe: ${formatBytes(exportJob.file_size_bytes)}.`) : ""}
          {exportJob.status === "completed" ? (
            <>
              {" "}
              <a href={`${DATA}/exports/${encodeURIComponent(exportJob.id)}/download`}>
                {t(locale, "Download JSON", "JSON herunterladen")}
              </a>
            </>
          ) : null}
        </div>
      ) : null}
    </section>

  );
}

function RestoreCard({ page, projects }: { page: BackupRestorePage; projects: ProjectOption[] }) {
  const { preview, restoreProjectId, restorePayload, restoreBackup } = page;
  const { confirming, setConfirming, handleRestoreFile, toggleRestoreSection, changeRestoreTarget } = useRestoreCard(page);
  const target = projects.find((item) => item.id === restoreProjectId);

  return (
    <>
      <RestoreBackupCard
        projects={projects}
        preview={preview}
        restoreFileName={page.restoreFileName}
        handleRestoreFile={handleRestoreFile}
        restoreProjectId={restoreProjectId}
        setRestoreProjectId={changeRestoreTarget}
        workspaceSections={page.workspaceSections}
        restoreSections={page.restoreSections}
        toggleRestoreSection={toggleRestoreSection}
        overwriteExisting={page.overwriteExisting}
        setOverwriteExisting={page.setOverwriteExisting}
        restoringSkills={page.restoringSkills}
        overwriteSkills={page.overwriteSkills}
        setOverwriteSkills={page.setOverwriteSkills}
        busy={page.busy}
        restorePayload={restorePayload}
        restoreBackup={async () => setConfirming(true)}
        importJob={page.importJob}
      />
      {confirming && target && preview && restorePayload ? (
        <RestoreConfirmDialog page={page} preview={preview} target={target}
          onCancel={() => setConfirming(false)} onConfirm={() => { setConfirming(false); void restoreBackup(); }} />
      ) : null}
    </>
  );
}
