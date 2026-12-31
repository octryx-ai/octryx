import { presentation } from "../../../providers/presentation";
import { text, type Locale } from "../../../i18n/index";

type Family = { label: string; slot: number; icon: string };

const KNOWN: Record<string, Family> = {
  ...presentation("families"),
  git_repository: { label: "Git repository", slot: 7, icon: "m7 6-6 6 6 6m10-12 6 6-6 6M14 3l-4 18" },
};
const DOCUMENT_ICON = "M5 2h10l4 4v16H5ZM9 11h6m-6 4h6";
const GERMAN: Record<string, string> = { git_repository: "Git-Repository", document: "Dokument" };

export function familyInfo(key: string, locale: Locale = "en"): Family {
  const family = Object.hasOwn(KNOWN, key) ? KNOWN[key]
    : { label: key.replaceAll("_", " ").replace(/^./, (first) => first.toUpperCase()), slot: 2, icon: DOCUMENT_ICON };
  return { ...family, label: text(locale, family.label, Object.hasOwn(GERMAN, key) ? GERMAN[key] : family.label) };
}
