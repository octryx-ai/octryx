// The sentences of Work › Runs in both languages. English comes from the run models; titles, step names, stop reasons
// and ids are recorded data and are never translated.
import { formatLocaleDateTime, localTimeZone, text, type Locale } from "../../i18n/index";
import {
  callsText, hasSeat, SEAT_LABELS, seatAmountText, seatHeading, seatSentence, seatShort, type SeatFigures, type SeatLabels,
} from "../../features/cost/seatEquivalent";
import { followUpFailure } from "../../features/workflowRun/workflowRunModel";
import { pauseTitle, runStatusLabel } from "../../features/workflowRun/workflowRunStatus";
import { matchesStatus, repeatText, STATUS_FILTERS, type RunStatusFilter } from "./workRunsList";
import { hasPullRequest, resultText, statusWord, stepText, waitingHeading, waitingText, type WorkRunRow } from "./workRunsModel";
import { runLabelText } from "./workRunsStatusText";

const SEAT_LABELS_DE: SeatLabels = {
  equivalent: "würde über API kosten (Listenpreis)",
  unpriced: "kein Listenpreis (nur Seat)",
};

export const runSeatLabels = (locale: Locale): SeatLabels => (locale === "de" ? SEAT_LABELS_DE : SEAT_LABELS);
export const runSeatHeading = (locale: Locale): string => seatHeading(runSeatLabels(locale));
export const runSeatSentence = (locale: Locale, figures: SeatFigures): string => seatSentence(figures, runSeatLabels(locale));

export function runSeatShort(locale: Locale, figures: SeatFigures): string {
  if (locale !== "de" || !hasSeat(figures)) return seatShort(figures);
  const amount = seatAmountText(figures);
  return amount ? `Seat ${amount} (Listenpreis)` : `Seat: ${callsText(figures.unpricedCalls)}, kein Listenpreis`;
}

export const runStatusText = (locale: Locale, run: WorkRunRow): string => runLabelText(locale, statusWord(run));

export function runWaitingHeading(locale: Locale, count: number): string {
  return locale === "de" && count ? `Wartet auf Sie · ${count}` : waitingHeading(count);
}

export function runWaitingText(locale: Locale, run: WorkRunRow): string {
  if (locale !== "de") return waitingText(run);
  if (run.status === "paused") return `Pausiert: ${runLabelText(locale, pauseTitle(run.pause_reason ?? "", run.pause ?? undefined))}`;
  const label = runLabelText(locale, runStatusLabel(run));
  const step = run.step?.title;
  return step && run.step?.kind !== "phase" ? `${step} · ${label}` : label;
}

export function runStepText(locale: Locale, run: WorkRunRow): string {
  const english = stepText(run);
  const step = run.step;
  if (locale !== "de" || !step?.title || !english) return english;
  if (english === `at ${step.title}`) return `bei ${step.title}`;
  return step.index && step.total ? `${step.title} · ${step.index} von ${step.total}` : english;
}

/** The cut stop reason of a run without a pull request opens in full. */
export const runReasonIsCut = (run: WorkRunRow): boolean => !hasPullRequest(run.pull_request) && resultText(run).endsWith("…");

export function runFollowUpText(locale: Locale, run: WorkRunRow): string {
  const failure = followUpFailure(run);
  if (!failure || locale !== "de" || !run.follow_up_failed) return failure?.text ?? "";
  const { workflow_key: key, message } = run.follow_up_failed;
  const reason = (message ?? "").trim();
  return `Die Triage ist fertig, aber ${key ? `„${key}“` : "der Folge-Workflow"} wurde nicht gestartet${reason ? `: ${reason}` : "."}`;
}

export function runRepeatText(locale: Locale, run: WorkRunRow): string {
  if (locale !== "de") return repeatText(run);
  const start = formatLocaleDateTime(locale, run.created_at, localTimeZone(), "");
  return [start ? `Gestartet ${start}` : "Start nicht gemeldet", `Lauf ${run.id.slice(0, 8)}`, "Auslöser nicht gemeldet"].join(" · ");
}

export function runProblemText(locale: Locale, message: string): string {
  return locale === "de" && message === "The runs could not be loaded." ? "Die Läufe konnten nicht geladen werden." : message;
}

export type RunStateCount = { status: RunStatusFilter; label: string; count: number };

/** How many runs stand where, from their recorded status; a state without runs is left out. */
export function runStateCounts(locale: Locale, runs: WorkRunRow[]): RunStateCount[] {
  return STATUS_FILTERS.filter(({ value }) => value !== "")
    .map(({ value, label }) => ({ status: value, label: runLabelText(locale, label), count: runs.filter((run) => matchesStatus(run, value)).length }))
    .filter(({ count }) => count > 0);
}

export function runApiTotalText(locale: Locale, total: number, count: number): string {
  return text(locale, `API cost of these ${count} runs: $${total.toFixed(2)}.`, `API-Kosten dieser ${count} Läufe: $${total.toFixed(2)}.`);
}
