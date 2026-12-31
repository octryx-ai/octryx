import { text, type Locale } from "../../i18n/index";
import { sessionCardFactsGerman } from "./codingSessionFactsGerman";
import { sessionsText } from "./codingSessionsGerman";
import type { CodingSessionSummary } from "./codingTypes";
import { validationLabel } from "./codingEvidenceModel";
import { blockerCountText, reviewSummaryLabel } from "./codingReviewSummary";

// Queue semantics and copy for the Coding cockpit (audit IDs 26, 27, 32, 33):
// every queue explains what it contains, when items appear and the next step,
// instead of one generic cockpit text.
// "sessions" is All; the queues are the filter tabs of Coding → Sessions.
export type CodingQueueKey = "sessions" | "running" | "review" | "blocked" | "completed";

export const CODING_QUEUE_KEYS: readonly CodingQueueKey[] = ["sessions", "running", "review", "blocked", "completed"];

export const ATTENTION_SESSION_STATES: ReadonlySet<string> = new Set([
  "blocked",
  "needs_replan",
  "needs_human_review",
  "changes_requested",
]);
const REVIEW_SESSION_STATES: ReadonlySet<string> = new Set(["review_ready", "pr_open"]);
const RUNNING_SESSION_STATES: ReadonlySet<string> = new Set(["implementing", "testing"]);

export const WORK_AREA_HREF = "/chat?area=work";
export const WORK_INTAKE_HREF = "/chat?area=work&work_view=intake";

export type CodingQueueEmptyAction =
  | { kind: "startSession"; label: string }
  | { kind: "clearSearch"; label: string }
  | { kind: "openQueue"; label: string; queue: CodingQueueKey }
  | { kind: "link"; label: string; href: string };

export type CodingQueueEmptyContent = {
  eyebrow: string;
  title: string;
  body: string;
  actions: CodingQueueEmptyAction[];
};

export function isCodingQueue(value: string): value is CodingQueueKey {
  return (CODING_QUEUE_KEYS as readonly string[]).includes(value);
}

export function sessionInQueue(session: Pick<CodingSessionSummary, "state">, queue: CodingQueueKey): boolean {
  if (queue === "sessions") return true;
  if (queue === "running") return RUNNING_SESSION_STATES.has(session.state);
  if (queue === "review") return REVIEW_SESSION_STATES.has(session.state);
  if (queue === "blocked") return ATTENTION_SESSION_STATES.has(session.state);
  return session.state === "completed";
}

type QueueContext = { queueCount: number; workItemCount: number; search: string; unavailableReviewCount?: number };

export function codingQueueEmptyState(
  queue: CodingQueueKey,
  // unavailableReviewCount: sessions without a current work review verdict; one of them may
  // hide a requested change, so an empty Blocked queue is then only "no known blocked session".
  context: QueueContext,
  locale: Locale = "en",
): CodingQueueEmptyContent {
  const content = queueEmptyContent(queue, context, locale);
  const fixed = (english: string) => sessionsText(locale, english);
  return {
    eyebrow: fixed(content.eyebrow),
    title: fixed(content.title),
    body: fixed(content.body),
    actions: content.actions.map((action) => ({ ...action, label: fixed(action.label) })),
  };
}

// The English copy; only sentences with a value in them are written in the shown language here.
function queueEmptyContent(queue: CodingQueueKey, context: QueueContext, locale: Locale): CodingQueueEmptyContent {
  const search = context.search.trim();
  if (context.queueCount > 0 && search) {
    return {
      eyebrow: "No matches",
      title: text(locale, `No coding session in this queue matches "${search}".`, `Keine Coding-Sitzung in dieser Liste entspricht „${search}“.`),
      body: "The search looks at work item keys, titles, repositories and branches. Clear it to see the whole queue.",
      actions: [{ kind: "clearSearch", label: "Clear search" }],
    };
  }
  if (queue === "sessions") return cockpitEmptyState(context.workItemCount, locale);
  if (queue === "running") {
    return {
      eyebrow: "Running",
      title: "No coding session is running.",
      body: "A session appears here while the agent implements or tests a change.",
      actions: [{ kind: "openQueue", label: "Open all sessions", queue: "sessions" }],
    };
  }
  if (queue === "review") {
    return {
      eyebrow: "Review queue",
      title: "No coding session is waiting for review.",
      body:
        "A session appears here when its code is ready for review or its pull request is open (Work → Pull requests). " +
        "Plans waiting for a reviewer's decision are listed under Work → Plans · Waiting for review.",
      actions: [
        { kind: "openQueue", label: "Open all sessions", queue: "sessions" },
        { kind: "link", label: "Open Work", href: WORK_AREA_HREF },
      ],
    };
  }
  if (queue === "blocked") return blockedEmptyState(context.unavailableReviewCount || 0, locale);
  return {
    eyebrow: "History",
    title: "No coding session is completed yet.",
    body:
      "Completed sessions are the history of finished work: the work item is done or closed. Each keeps its " +
      "change plan, evidence, checks and audit trail for later review.",
    actions: [{ kind: "openQueue", label: "Open all sessions", queue: "sessions" }],
  };
}

function blockedEmptyState(unavailable: number, locale: Locale): CodingQueueEmptyContent {
  if (unavailable > 0) {
    const sessions = `${unavailable} coding session${unavailable === 1 ? " has" : "s have"}`;
    const sessionsGerman = `${unavailable} Coding-${unavailable === 1 ? "Sitzung hat" : "Sitzungen haben"}`;
    return {
      eyebrow: "Blocked queue",
      title: "No known blocked coding session.",
      body: text(locale,
        `${sessions} no current work review verdict, so requested changes may not be counted here. Open the ` +
        "cockpit, select a session whose work review is unavailable and use Retry in its overview.",
        `${sessionsGerman} kein aktuelles Prüfergebnis, daher fehlen hier möglicherweise angeforderte Änderungen. Öffnen Sie ` +
        "alle Sitzungen, wählen Sie eine Sitzung ohne verfügbares Prüfergebnis und laden Sie es in ihrer Übersicht erneut."),
      actions: [{ kind: "openQueue", label: "Open all sessions", queue: "sessions" }],
    };
  }
  return {
    eyebrow: "Blocked queue",
    title: "No coding session is blocked.",
    body:
      "A session appears here when it needs a person: a failed check or preflight blocker, requested changes, a source " +
      "change after the plan was approved, or stale source evidence. Open the session to see the blocker, then " +
      "resolve it on the work item in Work or by creating a new change plan.",
    actions: [{ kind: "openQueue", label: "Open all sessions", queue: "sessions" }],
  };
}

function cockpitEmptyState(workItemCount: number, locale: Locale): CodingQueueEmptyContent {
  if (workItemCount === 0) {
    return {
      eyebrow: "Get started",
      title: "No work items to code on yet.",
      body:
        "Coding works on work items imported in Work. Work plans and reviews a task; Coding carries it out. Import " +
        "work items in Work → Intake, then start a coding session here.",
      actions: [{ kind: "link", label: "Open Work", href: WORK_AREA_HREF }],
    };
  }
  const items = `${workItemCount} work item${workItemCount === 1 ? " is" : "s are"}`;
  const itemsGerman = workItemCount === 1 ? "1 Vorgang ist" : `${workItemCount} Vorgänge sind`;
  return {
    eyebrow: "Sessions",
    title: "No coding session yet.",
    body: text(locale,
      `A coding session takes one work item from a change plan through implementation and checks to a pull request. ` +
      `${items} available. A work item also appears here once its source item carries the coding trigger label set ` +
      `in its intake (Work → Intake).`,
      `Eine Coding-Sitzung führt einen Vorgang vom Änderungsplan über Umsetzung und Prüfungen bis zum Pull Request. ` +
      `${itemsGerman} verfügbar. Ein Vorgang erscheint auch hier, sobald sein Eintrag in der Quelle das Coding-Label trägt, ` +
      `das in seinem Eingang festgelegt ist (Arbeit → Eingang).`),
    actions: [{ kind: "startSession", label: "Start coding session" }],
  };
}

// What the filter tabs do not say, as one short line, and only when it is true: how many
// sessions wait for a plan, and that an unreadable work review may hide a blocked session.
export function codingSessionsNote(
  sessions: Array<Pick<CodingSessionSummary, "state" | "phase"> & Partial<Pick<CodingSessionSummary, "review">>>,
  locale: Locale = "en",
): string | null {
  const ready = sessions.filter((session) => session.phase === "ready_to_plan").length;
  const unknownReviews = sessions.filter((session) => session.review?.status === "unavailable").length;
  const parts = [
    ready ? text(locale, `${ready} waiting for a plan`, `${ready} ohne Plan`) : "",
    unknownReviews
      ? text(locale, `${unknownReviews} work review${unknownReviews === 1 ? "" : "s"} unavailable, so Blocked may miss a session`,
        `${unknownReviews} ${unknownReviews === 1 ? "Prüfergebnis" : "Prüfergebnisse"} nicht verfügbar, daher fehlt unter „Blockiert“ möglicherweise eine Sitzung`)
      : "",
  ].filter(Boolean);
  return parts.length ? parts.join(" · ") : null;
}

/** The facts a session card does not show, as its tooltip. */
export function sessionCardFacts(session: CodingSessionSummary, locale: Locale = "en"): string {
  if (locale === "de") return sessionCardFactsGerman(session).join(" · ");
  return [
    session.repositories[0] || "Repository not planned yet",
    blockerCountText(session.blockerCount, session.review),
    `${session.recordedEvidenceCount} recorded evidence`,
    `${session.pullRequests.length} PRs`,
    validationLabel(session.validation),
    reviewSummaryLabel(session.review),
  ].join(" · ");
}
