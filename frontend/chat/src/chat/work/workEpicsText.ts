// Epic wording in both languages and the epic's next step. English comes from epicViewModel.ts; a recorded reason or
// phase without a German name is shown as it was recorded.
import { text, type Locale } from "../../i18n/index";
import {
  checksLabel, laneLabel, needsYouText, plural, reasonText, tasksDoneText,
  type EpicChecks, type EpicLane, type EpicProgress, type EpicProgressRow, type EpicProgressStory, type EpicProgressSummary,
} from "./epicViewModel";

const LANES_DE: Record<EpicLane, string> = { done: "Erledigt", in_review: "In Prüfung", in_progress: "In Arbeit", open: "Offen" };
const CHECKS_DE: Record<EpicChecks, string> = {
  failed: "Prüfläufe fehlgeschlagen", green: "Prüfläufe grün", running: "Prüfläufe laufen",
};

// The platform's own reasons (backend epic_progress/rules.py) and pull request states.
const REASONS_DE = new Map<string, string>([
  ["done", "Erledigt"], ["won't do", "Wird nicht umgesetzt"], ["merged", "Gemergt"], ["pull request open", "Pull Request offen"],
  ["review", "In Prüfung"], ["ready_to_merge", "Bereit zum Mergen"], ["changes_requested", "Änderungen angefordert"],
  ["validation", "Validierung"], ["running", "Läuft"], ["waiting", "Wartet"], ["paused", "Pausiert"], ["planning", "Planung"],
  ["plan_review", "Planprüfung"], ["development", "Entwicklung"], ["blocked", "Blockiert"],
  ["ready_for_development", "Bereit zur Entwicklung"], ["new", "Neu"], ["open", "Offen"], ["declined", "Abgelehnt"],
]);

export const laneText = (locale: Locale, lane: EpicLane) => (locale === "de" ? LANES_DE[lane] : laneLabel(lane));
export const checksText = (locale: Locale, checks: EpicChecks) => (locale === "de" ? CHECKS_DE[checks] : checksLabel(checks));

export function epicReasonText(locale: Locale, reason: string): string {
  return locale === "de" ? REASONS_DE.get(reason) ?? reasonText(reason) : reasonText(reason);
}

export function epicNeedsYouText(locale: Locale, summary: EpicProgressSummary): string {
  if (locale !== "de") return needsYouText(summary);
  return summary.needsYou ? `${summary.needsYou} ${plural(summary.needsYou, "wartet", "warten")} auf Sie` : "";
}

export function storiesText(locale: Locale, count: number): string {
  return `${count} ${text(locale, plural(count, "story", "stories"), plural(count, "Story", "Storys"))}`;
}

export function epicTasksDoneText(locale: Locale, story: EpicProgressStory): string {
  if (locale !== "de" || !story.tasks.length) return tasksDoneText(story);
  return `${story.tasksDone}/${story.tasks.length} Aufgaben erledigt`;
}

export type EpicNextStep = { kind: "needs_you" | "checks_failed"; row: EpicProgressRow } | { kind: "all_done" };

/** The one thing to do next, only from recorded facts; null when no recorded fact names one. */
export function epicNextStep(progress: EpicProgress): EpicNextStep | null {
  const rows = progress.stories.flatMap((story): EpicProgressRow[] => [story, ...story.tasks]);
  const waiting = rows.find((row) => row.needsYou);
  if (waiting) return { kind: "needs_you", row: waiting };
  const failed = rows.find((row) => row.checks === "failed");
  if (failed) return { kind: "checks_failed", row: failed };
  const { done, total } = progress.summary;
  return total > 0 && done === total ? { kind: "all_done" } : null;
}

export function epicProblemText(locale: Locale, message: string): string {
  return message || text(locale, "The epic could not be loaded.", "Das Epic konnte nicht geladen werden.");
}
