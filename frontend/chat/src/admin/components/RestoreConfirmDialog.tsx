import { text as t, useLocale } from "../../i18n/index";
import { ConfirmDialog } from "../../features/confirm/ConfirmDialog";
import type { ProjectOption } from "./backupRestoreJobTypes";
import { sectionLabel } from "./backupSectionText";
import type { BackupRestorePage } from "./useRestoreCard";

// What a restore will write and replace in the target Workspace, before it starts.
export function RestoreConfirmDialog({ page, preview, target, onCancel, onConfirm }: {
  page: BackupRestorePage;
  preview: NonNullable<BackupRestorePage["preview"]>;
  target: ProjectOption;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const locale = useLocale();
  const { restoreFileName, restoreSections, overwriteExisting, restoringSkills, overwriteSkills } = page;
  return (
    <ConfirmDialog title={t(locale, `Restore into ${target.name}?`, `In ${target.name} wiederherstellen?`)}
      confirmLabel={t(locale, "Confirm restore", "Wiederherstellung bestätigen")}
      onCancel={onCancel} onConfirm={onConfirm}>
      <p>{restoreFileName} · {preview.workspaceName} → <strong>{target.name}</strong></p>
      <p>{preview.sections.filter((item) => restoreSections.includes(item.id)).map((item) => sectionLabel(locale, item)).join(", ")}</p>
      {restoreSections.includes("project_config") ? <p>{t(locale, "The target configuration and description will be replaced.",
        "Konfiguration und Beschreibung des Ziels werden ersetzt.")}</p> : null}
      {overwriteExisting ? <p>{t(locale, "Matching actions and agents will be overwritten.", "Passende Aktionen und Agenten werden überschrieben.")}</p> : null}
      {restoringSkills ? <p>{overwriteSkills ? t(locale, "Draft skills can be replaced across all Workspaces.",
        "Skill-Entwürfe können in allen Workspaces ersetzt werden.") : t(locale, "Missing skills will be added for all Workspaces.",
        "Fehlende Skills werden für alle Workspaces ergänzt.")}</p> : null}
    </ConfirmDialog>
  );
}
