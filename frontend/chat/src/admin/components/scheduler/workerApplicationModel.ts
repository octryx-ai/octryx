// Whether the scheduling worker has applied a scheduler, from the additive
// `worker_application` field of the scheduler list/CRUD responses.
//
// It describes registration by the worker, never a run. Anything missing, malformed or
// unknown reads "Status not available", never Applied. A next run is shown as upcoming
// only when the worker applied this exact version and the date is readable and in the future.

import { formatLocaleDateTime, type Locale } from "../../../i18n/index";
import type { SchedulerWorkerApplication } from "../taskTypes";
import { workerWords } from "./workerApplicationText";

export const WORKER_APPLICATION_STATUSES = [
  "paused",
  "pending",
  "applied",
  "worker_unavailable",
  "invalid_schedule",
] as const;

export type WorkerStatusTone =
  | "applied"
  | "waiting"
  | "paused"
  | "problem"
  | "unknown";

export type WorkerStatusView = {
  tone: WorkerStatusTone;
  label: string;
  detail: string;
  /** Only for an applied scheduler with a readable, future next run. */
  nextRun: string | null;
};

/** The field when it has exactly the documented shape, else null. */
export function readWorkerApplication(
  value: unknown,
): SchedulerWorkerApplication | null {
  if (!value || typeof value !== "object") return null;
  const { status, next_run_at, timezone } = value as Record<string, unknown>;
  if (!(WORKER_APPLICATION_STATUSES as readonly unknown[]).includes(status))
    return null;
  if (next_run_at !== null && typeof next_run_at !== "string") return null;
  if (timezone !== null && typeof timezone !== "string") return null;
  return { status, next_run_at, timezone } as SchedulerWorkerApplication;
}

// "Mon 5 Oct 2026, 09:00": built from parts so locale punctuation cannot drift.
function englishTime(at: Date, zone: string): string {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("en-GB", {
      weekday: "short", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
      timeZone: zone,
    }).formatToParts(at).map((part) => [part.type, part.value]),
  );
  return `${parts.weekday} ${parts.day} ${parts.month} ${parts.year}, ${parts.hour}:${parts.minute}`;
}

// The time in the worker's zone, which is named: "Mon 5 Oct 2026, 09:00 (Europe/Zurich)".
function formatInZone(at: Date, timezone: string | null, locale: Locale): string {
  for (const zone of [timezone, "UTC"]) {
    if (!zone) continue;
    try {
      const time = locale === "de" ? formatLocaleDateTime(locale, at, zone, "") : englishTime(at, zone);
      if (time) return `${time} (${zone})`;
    } catch {
      // An unknown zone name falls through to UTC rather than to the browser's zone.
    }
  }
  return "";
}

// The worker registered this version: with no further run, a next run that is not current, or an upcoming one.
function presentApplied(
  application: SchedulerWorkerApplication,
  now: Date,
  locale: Locale,
): WorkerStatusView {
  const words = workerWords(locale);
  if (application.next_run_at === null) return { tone: "applied", ...words.noFurtherRun, nextRun: null };
  const at = new Date(application.next_run_at);
  if (Number.isNaN(at.getTime()) || at.getTime() <= now.getTime()) {
    return { tone: "waiting", ...words.notCurrent, nextRun: null };
  }
  return { tone: "applied", ...words.applied, nextRun: formatInZone(at, application.timezone, locale) };
}

export function presentWorkerApplication(
  value: unknown,
  now: Date,
  locale: Locale = "en",
): WorkerStatusView {
  const words = workerWords(locale);
  const application = readWorkerApplication(value);
  switch (application?.status) {
    case "paused":
      return { tone: "paused", ...words.paused, nextRun: null };
    case "pending":
      return { tone: "waiting", ...words.pending, nextRun: null };
    case "worker_unavailable":
      return { tone: "problem", ...words.workerUnavailable, nextRun: null };
    case "invalid_schedule":
      return { tone: "problem", ...words.invalidSchedule, nextRun: null };
    case "applied":
      return presentApplied(application, now, locale);
    default:
      return { tone: "unknown", ...words.unknown, nextRun: null };
  }
}
