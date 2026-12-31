// The words of the Schedules page in both languages. Scheduler, action and Workspace names are data, and so is the
// server's own wording of a schedule. Words that surround a value carry the space next to it.
import { formatRelative, timeOf } from "../../../features/format/dateTime";
import { formatLocaleDateTime, localTimeZone, type Locale } from "../../../i18n/index";

const EN = {
  newScheduler: "New scheduler",
  empty: "No schedulers yet.",
  needsAction: "No actions yet; a scheduler needs one to run.",
  openActions: "Open actions",
  listLabel: "Schedulers",
  starts: "Starts",
  runs: "Runs",
  nextRun: "Next run",
  state: "State",
  edit: "Edit",
  deleteMenu: "Delete…",
  pause: "Pause",
  resume: "Resume",
  paused: "Paused",
  notRunYet: "Not run yet",
  anAction: "an action",
  deleteTitle: (name: string) => `Delete scheduler ${name}?`,
  deleteIntake: "Its action no longer runs on this schedule. Saving the intake in Work › Intake sets it up again.",
  deleteBody: "Its action no longer runs on this schedule. The action itself stays.",
  deleteConfirm: (name: string) => `Delete ${name}`,
  deleted: (name: string) => `Scheduler ${name} deleted.`,
  check: "Check worker status",
  checking: "Checking…",
  checked: "Checked ",
  checkFailedBefore: "Worker status could not be checked: ",
  checkFailedAfter: ". The list shows the last known status.",
  workerNextRun: " · Next run ",
  scheduler: "Scheduler",
  description: "Description",
  lastRun: "Last run",
  worker: "Worker",
  managedIn: "Managed in",
  intake: "Work › Intake",
  ownSchedule: "The action's own schedule",
};

export type SchedulerWords = typeof EN;

const DE: SchedulerWords = {
  newScheduler: "Neuer Zeitplan",
  empty: "Noch keine Zeitpläne.",
  needsAction: "Noch keine Aktionen; ein Zeitplan braucht eine, die er starten kann.",
  openActions: "Aktionen öffnen",
  listLabel: "Zeitpläne",
  starts: "Startet",
  runs: "Läuft",
  nextRun: "Nächster Lauf",
  state: "Zustand",
  edit: "Bearbeiten",
  deleteMenu: "Löschen…",
  pause: "Pausieren",
  resume: "Fortsetzen",
  paused: "Pausiert",
  notRunYet: "Noch nicht gelaufen",
  anAction: "eine Aktion",
  deleteTitle: (name) => `Zeitplan ${name} löschen?`,
  deleteIntake: "Die Aktion läuft nicht mehr nach diesem Zeitplan. Das Speichern der Aufnahme unter Work › Intake richtet ihn wieder ein.",
  deleteBody: "Die Aktion läuft nicht mehr nach diesem Zeitplan. Die Aktion selbst bleibt bestehen.",
  deleteConfirm: (name) => `${name} löschen`,
  deleted: (name) => `Zeitplan ${name} gelöscht.`,
  check: "Worker-Status prüfen",
  checking: "Wird geprüft…",
  checked: "Geprüft um ",
  checkFailedBefore: "Der Worker-Status konnte nicht geprüft werden: ",
  checkFailedAfter: ". Die Liste zeigt den zuletzt bekannten Status.",
  workerNextRun: " · Nächster Lauf ",
  scheduler: "Zeitplan",
  description: "Beschreibung",
  lastRun: "Letzter Lauf",
  worker: "Worker",
  managedIn: "Verwaltet in",
  intake: "Work › Intake",
  ownSchedule: "Eigener Zeitplan der Aktion",
};

export const schedulerWords = (locale: Locale): SchedulerWords => (locale === "de" ? DE : EN);

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

function germanSpan(span: number): string {
  if (span < HOUR) return `${Math.floor(span / MINUTE)} Min.`;
  if (span < DAY) return `${Math.floor(span / HOUR)} Std.`;
  const days = Math.floor(span / DAY);
  return days === 1 ? "1 Tag" : `${days} Tagen`;
}

/** A run's time relative to now ("in 11 min", "3 h ago"); empty when it is missing or unreadable. */
export function runTime(locale: Locale, value: string | null | undefined): string {
  if (locale !== "de") return formatRelative(value, "");
  const time = timeOf(value);
  if (time === null) return "";
  const diff = Date.now() - time;
  const span = Math.abs(diff);
  if (span < MINUTE) return diff < 0 ? "in weniger als einer Minute" : "gerade eben";
  if (diff < 0 ? span >= DAY : span >= 7 * DAY) return formatLocaleDateTime(locale, time, localTimeZone(), "");
  return `${diff < 0 ? "in" : "vor"} ${germanSpan(span)}`;
}
