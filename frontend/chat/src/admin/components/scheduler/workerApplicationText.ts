// What the scheduling worker did with a scheduler, in both languages: a short label and its one-sentence reason.
import type { Locale } from "../../../i18n/index";

type WorkerWords = { label: string; detail: string };

const EN = {
  unknown: {
    label: "Status not available",
    detail: "This server did not report whether the scheduling worker has applied this scheduler.",
  },
  noFurtherRun: {
    label: "Applied by the worker",
    detail: "The worker registered this version; its schedule has no further run.",
  },
  notCurrent: {
    label: "Applied, next run not current",
    detail: "The worker's last reported next run is unreadable or already past. Check again in a moment.",
  },
  applied: {
    label: "Applied by the worker",
    detail: "The worker registered this version. This is not a record of runs.",
  },
  paused: {
    label: "Paused",
    detail:
      "This schedule adds no new runs to the queue while paused. Runs it already queued or that are running are not cancelled, and other triggers of the linked action are not affected.",
  },
  pending: {
    label: "Waiting for the worker",
    detail: "Saved, but the scheduling worker has not confirmed this version yet. Check again in a moment.",
  },
  workerUnavailable: {
    label: "No scheduling worker",
    detail:
      "No scheduling worker is registering schedules right now, so this schedule adds no new runs to the queue until one is available. Runs already queued are not affected and may still start.",
  },
  invalidSchedule: {
    label: "Schedule not usable",
    detail: "The scheduling worker could not schedule this expression. Edit the schedule to fix it.",
  },
} satisfies Record<string, WorkerWords>;

const DE: Record<keyof typeof EN, WorkerWords> = {
  unknown: {
    label: "Status nicht verfügbar",
    detail: "Dieser Server hat nicht gemeldet, ob der Zeitplan-Worker diesen Zeitplan übernommen hat.",
  },
  noFurtherRun: {
    label: "Vom Worker übernommen",
    detail: "Der Worker hat diese Version registriert; der Zeitplan hat keinen weiteren Lauf.",
  },
  notCurrent: {
    label: "Übernommen, nächster Lauf nicht aktuell",
    detail: "Der zuletzt gemeldete nächste Lauf ist nicht lesbar oder schon vorbei. Prüfen Sie es gleich noch einmal.",
  },
  applied: {
    label: "Vom Worker übernommen",
    detail: "Der Worker hat diese Version registriert. Das ist kein Nachweis über Läufe.",
  },
  paused: {
    label: "Pausiert",
    detail:
      "Dieser Zeitplan stellt keine neuen Läufe in die Warteschlange, solange er pausiert ist. Wartende und laufende Läufe werden nicht abgebrochen, und andere Auslöser der verknüpften Aktion sind nicht betroffen.",
  },
  pending: {
    label: "Wartet auf den Worker",
    detail: "Gespeichert, aber der Zeitplan-Worker hat diese Version noch nicht bestätigt. Prüfen Sie es gleich noch einmal.",
  },
  workerUnavailable: {
    label: "Kein Zeitplan-Worker",
    detail:
      "Zurzeit registriert kein Zeitplan-Worker Zeitpläne. Dieser Zeitplan stellt deshalb keine neuen Läufe in die Warteschlange, bis einer verfügbar ist. Bereits wartende Läufe sind nicht betroffen und können noch starten.",
  },
  invalidSchedule: {
    label: "Zeitplan nicht verwendbar",
    detail: "Der Zeitplan-Worker konnte diesen Ausdruck nicht einplanen. Bearbeiten Sie den Zeitplan, um das zu beheben.",
  },
};

export const workerWords = (locale: Locale): Record<keyof typeof EN, WorkerWords> => (locale === "de" ? DE : EN);
