import type { AdminExternalNavEntry } from "../../features/navigation/AdminExternalNav";
import { text, type Locale } from "../../i18n/index";
import { WORK_AREA_ENTRIES } from "../work/workAreaMenu";
import { workEntryText, workGroupText } from "../work/workNavText";
import { CodingNavIcon } from "./CodingAreaNav";

export const engineeringLabel = (locale: Locale) => text(locale, "Engineering knowledge", "Technisches Wissen");

export function engineeringMenu(locale: Locale, open: (view: string) => void): AdminExternalNavEntry[] {
  const entries = WORK_AREA_ENTRIES.filter((item) => item.host === "coding").map((item) => ({
    group: workGroupText(locale, item.group), key: "coding:" + item.key, label: workEntryText(locale, item),
    icon: <CodingNavIcon navKey={item.key} />, onSelect: () => open(item.key),
  }));
  return [...entries, { group: workGroupText(locale, "Configure"), key: "coding:knowledge",
    label: engineeringLabel(locale), icon: <CodingNavIcon navKey="knowledge" />, current: true, onSelect: () => {} }];
}
