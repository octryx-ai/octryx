import type { Locale } from "../../i18n/index";
import type { RestoreSectionId } from "./backupRestoreModel";

const sections: Record<RestoreSectionId, string> = {
  project_config: "Workspace-Konfiguration", tasks: "Aktionen", agents: "Agenten", skills: "Skills (plattformweit)",
};

export function sectionLabel(locale: Locale, section: { id: RestoreSectionId; label: string }) {
  return locale === "de" ? sections[section.id] : section.label;
}
