// The German words for the intake choices the shared draft and sync models name in English. Choices are looked up by
// their stable key; a key without German words keeps the model's own label.
import { formatLocaleDateTime, localTimeZone, text, type Locale } from "../../../i18n/index";
import { formatRelativeTime } from "../../../features/format/formatters";
import { AUTOMATION_CHOICES, SCHEDULE_CHOICES, STEPS } from "../../../features/work/intake/workIntakeDraft";
import { SYNC_MODE_REFUSAL, cardSyncLabel, syncChoices } from "../../../features/work/intake/intakeSyncModel";
import type { IntakeSummary } from "../../../features/work/intake/workIntakeTypes";

export type ChoiceText = { title: string; hint: string };

const STEPS_DE = ["Quelle", "Was", "Wann", "Wie", "Vorschau"];

const SCHEDULES_DE: Record<string, ChoiceText> = {
  manual: { title: "Nur manuell", hint: "Start auf dieser Seite" },
  every_15_min: { title: "Alle 15 Min.", hint: "Empfohlen für aktive Projekte" },
  hourly: { title: "Stündlich", hint: "" },
  every_4_hours: { title: "Alle 4 Std.", hint: "" },
  daily_0600: { title: "Täglich 06:00", hint: "Zeitzone des Workspace" },
};

const AUTOMATION_DE: Record<string, ChoiceText> = {
  needs_review: { title: "Nur vorschlagen", hint: "Der Eintrag landet im Eingang; ein Mensch beginnt die Arbeit." },
  direct: { title: "Agent darf starten", hint: "Einträge mit dem Automations-Label erhalten automatisch einen Plan." },
  human_only: { title: "Nur Menschen", hint: "Der Eintrag wird verfolgt; der Agent bearbeitet ihn nie." },
};

const SYNC_CHOICES_DE: Record<string, string> = {
  dry_run_only: "Nur Probelauf (Rückschreiben nur als Vorschau, nichts wird geschrieben)",
  execute: "Schreiben (jedes Rückschreiben braucht weiterhin die Bestätigung eines Menschen)",
};

const PROBLEMS_DE: Record<string, string> = {
  "Pick one of this Workspace's connections.": "Wähle eine Verbindung dieses Workspace.",
  "Pick at least one project.": "Wähle mindestens ein Projekt.",
  "Pick at least one table.": "Wähle mindestens eine Tabelle.",
  "Enter the cron expression or pick a preset.": "Gib den Cron-Ausdruck ein oder wähle eine Vorgabe.",
  [SYNC_MODE_REFUSAL]: "Wähle eine der Synchronisierungen: dem Workflow folgen, nur Probelauf oder Schreiben.",
};

export const stepTitles = (locale: Locale): string[] => STEPS.map((title, index) => text(locale, title, STEPS_DE[index]));

const chosenText = (locale: Locale, own: ChoiceText, german?: ChoiceText): ChoiceText => (locale === "de" && german ? german : own);

export const scheduleChoices = (locale: Locale) => SCHEDULE_CHOICES.map((choice) => ({
  preset: choice.preset, ...chosenText(locale, { title: choice.label, hint: choice.hint }, SCHEDULES_DE[choice.preset]),
}));

export const automationChoices = (locale: Locale) => AUTOMATION_CHOICES.map((choice) => ({
  mode: choice.mode, ...chosenText(locale, { title: choice.label, hint: choice.hint }, AUTOMATION_DE[choice.mode]),
}));

export const scheduleTitle = (preset: string, english: string, locale: Locale) => text(locale, english, SCHEDULES_DE[preset]?.title ?? english);
export const automationTitle = (mode: string, english: string, locale: Locale) => text(locale, english, AUTOMATION_DE[mode]?.title ?? english);

/** A check's sentence in the chosen language; one without German words shows as given. */
export const problemText = (sentence: string, locale: Locale): string => text(locale, sentence, PROBLEMS_DE[sentence] ?? sentence);

function syncWordsDe(mode: string | null | undefined): string {
  if (mode === "execute") return "Schreiben";
  return mode === "dry_run_only" ? "Nur Probelauf" : "Kein Modus gesetzt, nichts wird geschrieben";
}

export function syncChoicesText(workflowMode: string | null | undefined, locale: Locale) {
  const choices = syncChoices(workflowMode);
  if (locale !== "de") return choices;
  const now = workflowMode === undefined ? "wird gelesen…" : syncWordsDe(workflowMode);
  return choices.map(({ value, label }) => ({ value,
    label: value ? SYNC_CHOICES_DE[value] ?? label : `Dem Workflow des Workspace folgen (jetzt: ${now})` }));
}

export function cardSyncText(intake: Pick<IntakeSummary, "sync_mode" | "effective_sync_mode" | "workflow_sync_mode">, locale: Locale) {
  const shown = cardSyncLabel(intake);
  return { ...shown, text: text(locale, shown.text, syncWordsDe(intake.effective_sync_mode)) };
}

/** English reads a moment as "5 min ago"; German shows its date and time. Empty when there is none. */
export const momentText = (value: string | null, locale: Locale): string =>
  locale === "de" ? formatLocaleDateTime(locale, value, localTimeZone(), "") : formatRelativeTime(value);
