import { workStateKey, workStateLabel } from "../../chat/moduleApi";
import type { Locale } from "../../i18n/index";

const GERMAN: Record<string, string> = {
  intake: "Eingang",
  clarification: "Klärung",
  ready_for_plan: "Bereit für Plan",
  planning: "Planung",
  plan_review: "Planprüfung",
  ready_for_development: "Bereit für Entwicklung",
  development: "Entwicklung",
  validation: "Validierung",
  review: "Prüfung",
  changes_requested: "Änderungen angefordert",
  ready_to_merge: "Bereit zum Zusammenführen",
  done: "Erledigt",
  blocked: "Blockiert",
  rejected: "Abgelehnt",
};

/** A workflow's own state is data and keeps its wording in every language. */
export function workStateWords(value: string | null | undefined, locale: Locale): string {
  const key = workStateKey(value);
  const known = Object.prototype.hasOwnProperty.call(GERMAN, key);
  return locale === "de" && known ? GERMAN[key] : workStateLabel(value);
}
