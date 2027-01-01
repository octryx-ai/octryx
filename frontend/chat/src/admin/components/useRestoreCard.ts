import { useRef, useState } from "react";

import { text as t, useLocale } from "../../i18n/index";
import { parseBackupFile, summarizeBackupFile, type RestoreSectionId } from "./backupRestoreModel";
import type { useBackupRestore } from "./useBackupRestore";

export type BackupRestorePage = ReturnType<typeof useBackupRestore>;

// Choosing the backup file, the target Workspace and the sections of a restore, and whether it waits for confirmation.
export function useRestoreCard(page: BackupRestorePage) {
  const {
    setRestoreProjectId, setRestoreSections, setOverwriteExisting, setOverwriteSkills,
    setImportJob, setRestorePayload, setRestoreFileName, setError,
  } = page;
  const locale = useLocale();
  const fileVersion = useRef(0);
  const [confirming, setConfirming] = useState(false);

  const handleRestoreFile = async (file: File | null) => {
    const version = ++fileVersion.current;
    setConfirming(false);
    setOverwriteExisting(false);
    setOverwriteSkills(false);
    setRestoreSections([]);
    setError(null);
    setImportJob(null);
    setRestorePayload(null);
    setRestoreFileName("");
    if (!file) return;
    try {
      const payload = parseBackupFile(await file.text());
      if (version !== fileVersion.current) return;
      setRestorePayload(payload);
      setRestoreSections(summarizeBackupFile(payload).sections.filter((item) => item.included && item.id !== "skills").map((item) => item.id));
      setRestoreFileName(file.name);
      setError(null);
    } catch (err) {
      if (version === fileVersion.current) setError(err instanceof Error ? err.message : t(locale, "Could not read backup file", "Datei nicht lesbar"));
    }
  };

  const toggleRestoreSection = (sectionId: RestoreSectionId, checked: boolean) => {
    if (sectionId === "skills" && !checked) setOverwriteSkills(false);
    setRestoreSections((current) =>
      checked ? Array.from(new Set([...current, sectionId])) : current.filter((item) => item !== sectionId),
    );
  };

  const changeRestoreTarget = (value: string) => {
    setImportJob(null);
    setRestoreProjectId(value);
    setOverwriteExisting(false);
    setOverwriteSkills(false);
    setRestoreSections((items) => items.filter((id) => id !== "skills"));
  };

  return { confirming, setConfirming, handleRestoreFile, toggleRestoreSection, changeRestoreTarget };
}
