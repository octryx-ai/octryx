import { text as t, useLocale } from "../../i18n/index";
import { sectionLabel } from "./backupSectionText";
// Restore card of Backup & restore: backup file and its preview, target Workspace, sections and skills options.
import {
  humanizeSectionKey,
  type RESTORE_SECTION_OPTIONS,
  type RestoreSectionId,
  type summarizeBackupFile,
} from "./backupRestoreModel";
import type { DataTransferJob, ProjectOption } from "./backupRestoreJobTypes";
import { WorkspaceSelect } from "./BackupWorkspaceSelect";
import { LocalizedFileInput } from "./LocalizedFileInput";

type RestoreBackupCardProps = {
  projects: ProjectOption[];
  preview: ReturnType<typeof summarizeBackupFile> | null;
  restoreFileName: string;
  handleRestoreFile: (file: File | null) => Promise<void>;
  restoreProjectId: string;
  setRestoreProjectId: (value: string) => void;
  workspaceSections: (typeof RESTORE_SECTION_OPTIONS)[number][];
  restoreSections: RestoreSectionId[];
  toggleRestoreSection: (sectionId: RestoreSectionId, checked: boolean) => void;
  overwriteExisting: boolean;
  setOverwriteExisting: (value: boolean) => void;
  restoringSkills: boolean;
  overwriteSkills: boolean;
  setOverwriteSkills: (value: boolean) => void;
  busy: boolean;
  restorePayload: Record<string, unknown> | null;
  restoreBackup: () => Promise<void>;
  importJob: DataTransferJob | null;
};

export function RestoreBackupCard(props: RestoreBackupCardProps) {
  const { projects, preview, restoreFileName, handleRestoreFile, restoreProjectId, setRestoreProjectId } = props;
  const target = projects.some((project) => project.id === restoreProjectId);
  const { overwriteExisting, setOverwriteExisting, busy, restorePayload, restoreSections, restoreBackup, importJob } = props;
  const locale = useLocale();
  return (
    <section className="backup-restore__card" aria-label={t(locale, "Restore backup", "Sicherung wiederherstellen")}>
      <h2>{t(locale, "Restore backup", "Sicherung wiederherstellen")}</h2>
      <label className="backup-restore__field">
        <span>
          {t(locale, "Backup file", "Sicherungsdatei")} <span className="backup-restore__required" aria-hidden="true">*</span>
        </span>
        <LocalizedFileInput label={t(locale, "Backup file", "Sicherungsdatei")} required disabled={busy} accept="application/json,.json"
          onFile={(file) => void handleRestoreFile(file)} />
      </label>
      {preview ? <BackupPreview preview={preview} restoreFileName={restoreFileName} /> : null}
      <WorkspaceSelect
        label={t(locale, "Target workspace", "Ziel-Workspace")}
        disabled={busy || undefined}
        value={restoreProjectId}
        projects={projects}
        onChange={setRestoreProjectId}
      />
      <RestoreSectionChecks {...props} />
      <label className="backup-restore__check">
        <input
          type="checkbox"
          checked={overwriteExisting}
          onChange={(event) => setOverwriteExisting(event.target.checked)}
        />
        <span>{t(locale, "Overwrite matching existing actions and agents", "Passende Aktionen und Agenten überschreiben")}</span>
      </label>
      <SkillChoices {...props} />
      <div className="backup-restore__actions">
        <button
          type="button"
          className="admin-panel__action-btn admin-panel__action-btn--primary"
          onClick={() => void restoreBackup()}
          disabled={busy || !target || !restorePayload || restoreSections.length === 0}
        >
          {t(locale, "Restore backup", "Sicherung wiederherstellen")}
        </button>
      </div>
      {importJob ? (
        <div className="admin-panel__note">
          {t(locale, "Restore is", "Wiederherstellungsstatus:")} {importJob.status}. {t(locale, "Rows:", "Zeilen:")} {importJob.rows_success ?? 0}/{importJob.rows_total ?? 0}
          {importJob.rows_failed ? t(locale, `, failed: ${importJob.rows_failed}`, `, fehlgeschlagen: ${importJob.rows_failed}`) : ""}.
        </div>
      ) : null}
    </section>
  );
}

function BackupPreview({
  preview,
  restoreFileName,
}: {
  preview: NonNullable<RestoreBackupCardProps["preview"]>;
  restoreFileName: string;
}) {
  const locale = useLocale();
  return (
    <div className="backup-restore__preview" aria-label={t(locale, "Backup file preview", "Vorschau der Sicherung")}>
      <p>
        <strong>{restoreFileName}</strong> · {t(locale, "workspace", "Workspace")} <strong>{preview.workspaceName}</strong> ·
        {t(locale, "format", "Format")} {preview.formatVersion}
      </p>
      <ul>
        {preview.sections.map((section) => (
          <li key={section.id}>
            {sectionLabel(locale, section)}:{" "}
            {section.included
              ? section.count == null
                ? t(locale, "included", "enthalten")
                : t(locale, `${section.count} item${section.count === 1 ? "" : "s"}`, `${section.count} ${section.count === 1 ? "Eintrag" : "Einträge"}`)
              : t(locale, "not in this backup", "nicht in dieser Sicherung")}
          </li>
        ))}
      </ul>
      {preview.excludedSections.length ? (
        <p className="admin-panel__hint">
          {t(locale, "Never included:", "Nie enthalten:")} {preview.excludedSections.map(humanizeSectionKey).join(", ")}.
        </p>
      ) : null}
    </div>
  );
}

function RestoreSectionChecks({
  preview,
  workspaceSections,
  restoreSections,
  toggleRestoreSection,
}: Pick<RestoreBackupCardProps, "preview" | "workspaceSections" | "restoreSections" | "toggleRestoreSection">) {
  const locale = useLocale();
  return (
    <fieldset className="backup-restore__checks">
      <legend>{t(locale, "Restore into this Workspace", "In diesem Workspace wiederherstellen")}</legend>
      {workspaceSections.map((section) => (
        <label key={section.id} className="backup-restore__check">
          <input
            type="checkbox"
            disabled={preview?.sections.find((item) => item.id === section.id)?.included === false || undefined}
            checked={restoreSections.includes(section.id)}
            onChange={(event) => toggleRestoreSection(section.id, event.target.checked)}
          />
          <span>{sectionLabel(locale, section)}</span>
        </label>
      ))}
      <p className="admin-panel__hint">
        {t(locale, "Workspace configuration replaces the target Workspace's configuration and description; whether it is active stays as it is.",
          "Die Workspace-Konfiguration ersetzt die Konfiguration und Beschreibung des Ziels. Der Aktivierungsstatus bleibt unverändert.")}
      </p>
    </fieldset>
  );
}

function SkillChoices({
  preview,
  restoringSkills,
  overwriteSkills,
  toggleRestoreSection,
  setOverwriteSkills,
}: Pick<RestoreBackupCardProps, "preview" | "restoringSkills" | "overwriteSkills" | "toggleRestoreSection" | "setOverwriteSkills">) {
  const locale = useLocale();
  return (
    <fieldset className="backup-restore__checks" data-testid="backup-skills">
      <legend>{t(locale, "Platform-wide skills", "Plattformweite Skills")}</legend>
      <p className="sk-warn">
        {t(locale, "Skills belong to every Workspace. Restoring them adds the missing ones as catalog drafts; existing skills are kept unless you choose to replace them, and a published skill changes only through the skill catalog.",
          "Skills gelten für alle Workspaces. Fehlende Skills werden als Entwürfe ergänzt. Bestehende Entwürfe bleiben ohne ausdrückliche Ersetzung erhalten. Veröffentlichte Skills lassen sich nur im Katalog ändern.")}
      </p>
      <label className="backup-restore__check">
        <input
          type="checkbox"
          disabled={preview?.sections.find((item) => item.id === "skills")?.included === false && !restoringSkills || undefined}
          checked={restoringSkills}
          data-testid="backup-restore-skills"
          onChange={(event) => toggleRestoreSection("skills", event.target.checked)}
        />
        <span>{t(locale, "Restore skills from this backup", "Skills aus dieser Sicherung wiederherstellen")}</span>
      </label>
      <label className="backup-restore__check">
        <input
          type="checkbox"
          checked={restoringSkills && overwriteSkills}
          disabled={!restoringSkills}
          data-testid="backup-overwrite-skills"
          onChange={(event) => setOverwriteSkills(event.target.checked)}
        />
        <span>{t(locale, "Replace existing draft skills with the backup's version (changes them for every Workspace)", "Bestehende Skill-Entwürfe für alle Workspaces durch die gesicherte Version ersetzen")}</span>
      </label>
    </fieldset>
  );
}
