import { getLocale, text, useLocale } from "../../../i18n/index";

const english = (en: string, _de: string) => en;
const german = (_en: string, de: string) => de;

export function useOpsText() {
  return useLocale() === "de" ? german : english;
}

// For commands and column definitions constructed by the subscribed page.
export const currentText = (en: string, de: string) => text(getLocale(), en, de);

const STATUS: Record<string, string> = {
  failing: "ausgefallen", degraded: "eingeschränkt", unknown: "unbekannt", disabled: "deaktiviert",
  waiting: "wartend", cost: "Kosten", other: "sonstige", approved: "genehmigt", denied: "verweigert",
  rejected: "abgelehnt", expired: "abgelaufen", remedied: "behoben", allowed: "erlaubt",
  needs_approval: "Freigabe erforderlich", needs_clarification: "Klärung erforderlich",
  completed: "abgeschlossen", failed: "fehlgeschlagen", blocked: "blockiert", running: "läuft",
  paused: "pausiert", stopped: "angehalten", attention: "Handlungsbedarf", device: "Gerät",
};

export const statusText = (key: string, fallback: string = key) =>
  getLocale() === "de" && Object.hasOwn(STATUS, key) ? STATUS[key] : fallback;
