// Schedulers tab: a scheduler row in words (starts, next and last run, state) and its toggle and delete wording.
import type { Locale } from "../../../i18n/index";
import type { StatusTone } from "../../../layout/StatusLabel";
import { runTime, schedulerWords } from "./schedulerText";
import type { WorkerStatusView } from "./workerApplicationModel";
import type { PanelScheduler } from "../taskTypes";

// "3 h ago · success" in words; "Not run yet" when the server reports no run.
export function lastRunLine(scheduler: PanelScheduler, locale: Locale = "en"): string {
  return scheduler.last_run?.at
    ? `${runTime(locale, scheduler.last_run.at)} · ${scheduler.last_run.status}`
    : schedulerWords(locale).notRunYet;
}

// The next run in words: the server's next_run, else the worker's registered next run; none while paused.
export function nextRunLine(scheduler: PanelScheduler, worker: WorkerStatusView, locale: Locale = "en"): string {
  if (!scheduler.is_active) return schedulerWords(locale).paused;
  return runTime(locale, scheduler.next_run) || worker.nextRun || "—";
}

/** The next run first; active ones without a known next run after them, paused ones last. */
export function sortSchedulers(schedulers: PanelScheduler[]): PanelScheduler[] {
  const rank = (scheduler: PanelScheduler) => {
    if (!scheduler.is_active) return Number.MAX_VALUE;
    const time = Date.parse(scheduler.next_run ?? scheduler.worker_application?.next_run_at ?? "");
    return Number.isNaN(time) ? Number.MAX_SAFE_INTEGER : time;
  };
  return [...schedulers].sort((left, right) => rank(left) - rank(right));
}

const WORKER_TONES: Record<WorkerStatusView["tone"], StatusTone> = {
  applied: "neutral",
  waiting: "info",
  paused: "neutral",
  problem: "problem",
  unknown: "neutral",
};

// One state per row. A paused scheduler reads "Paused"; an active one shows the worker status,
// whose one-sentence reason is the tooltip and is spelled out in the side panel.
export function schedulerState(
  scheduler: PanelScheduler, worker: WorkerStatusView, locale: Locale = "en",
): { label: string; tone: StatusTone } {
  if (!scheduler.is_active) return { label: schedulerWords(locale).paused, tone: "neutral" };
  return { label: worker.label, tone: WORKER_TONES[worker.tone] };
}

export function startsLine(scheduler: PanelScheduler, locale: Locale = "en"): string {
  const action = scheduler.task_name || schedulerWords(locale).anAction;
  return scheduler.workspace_name ? `${action} · ${scheduler.workspace_name}` : action;
}

export function toggleLabel(scheduler: PanelScheduler, locale: Locale = "en"): string {
  const words = schedulerWords(locale);
  return scheduler.is_active ? words.pause : words.resume;
}

export function deleteQuestion(
  scheduler: PanelScheduler,
  onDeleteScheduler: (id: string, name: string) => void | Promise<void>,
  locale: Locale = "en",
) {
  const words = schedulerWords(locale);
  return {
    title: words.deleteTitle(scheduler.name),
    body: <p>{scheduler.managed_by_work ? words.deleteIntake : words.deleteBody}</p>,
    confirmLabel: words.deleteConfirm(scheduler.name),
    done: words.deleted(scheduler.name),
    run: async () => { await onDeleteScheduler(scheduler.id, scheduler.name); },
  };
}
