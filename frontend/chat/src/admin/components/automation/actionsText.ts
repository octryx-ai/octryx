// The words of the Actions list in both languages. Action, scheduler and webhook names are data.
import type { Locale } from "../../../i18n/index";

const EN = {
  newAction: "New action",
  empty: "No actions yet.",
  listLabel: "Actions",
  action: "Action",
  name: "Name",
  startedBy: "Started by",
  type: "Type",
  lastRun: "Last run",
  never: "Never",
  state: "State",
  paused: "Paused",
  running: "Running",
  active: "Active",
  unknown: "Unknown",
};

export type ActionsWords = typeof EN;

const DE: ActionsWords = {
  newAction: "Neue Aktion",
  empty: "Noch keine Aktionen.",
  listLabel: "Aktionen",
  action: "Aktion",
  name: "Name",
  startedBy: "Gestartet durch",
  type: "Typ",
  lastRun: "Letzter Lauf",
  never: "Nie",
  state: "Zustand",
  paused: "Pausiert",
  running: "Läuft",
  active: "Aktiv",
  unknown: "Unbekannt",
};

export const actionsWords = (locale: Locale): ActionsWords => (locale === "de" ? DE : EN);

const GERMAN_RUN_STATUS = new Map<string, string>([
  ["success", "Erfolgreich"], ["completed", "Abgeschlossen"], ["completed_with_warnings", "Mit Warnungen abgeschlossen"],
  ["failed", "Fehlgeschlagen"], ["error", "Fehler"], ["running", "Läuft"], ["queued", "In der Warteschlange"],
  ["pending", "Ausstehend"], ["cancelled", "Abgebrochen"], ["timeout", "Zeitüberschreitung"], ["skipped", "Übersprungen"],
]);

/** A run's status in words; one this list does not know reads as the server's own words. */
export function runStatusText(locale: Locale, status: string): string {
  const german = locale === "de" ? GERMAN_RUN_STATUS.get(status) : undefined;
  if (german) return german;
  const words = status.replace(/_/g, " ").trim();
  return words ? words.charAt(0).toUpperCase() + words.slice(1) : actionsWords(locale).unknown;
}
