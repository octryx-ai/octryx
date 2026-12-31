import { useCallback, useEffect, useRef, useState, type ComponentProps } from "react";
import { isDone, needsYou, problemItems } from "./companionGroups";
import { nowGroups } from "./companionNowGroups";
import { type Attention, type AttentionItem } from "../../features/companion/companionTypes";
import { HANDOVER_ACCEPTED, quietUntilText } from "./companionHandoverModel";
import { CompanionFooter, type CompanionFooterProps } from "./CompanionFooter";
import type { Accepted } from "./CompanionItemCard";
import { CompanionJobs } from "./CompanionJobs";
import { CompanionPool } from "./CompanionPool";
import { CompanionSection } from "./CompanionSection";
import { SidePanel } from "../../layout/SidePanel";
import type { WatchJob } from "./CompanionJobDetail";

// The companion's side panel: the design system's SidePanel over the dimmed page, like every other side panel.
// Escape, ✕ and a click on the dimmed page close it. What needs the
// person comes first, then problems, what runs and what is done, each run in exactly one of them;
// quiet hours and browser notifications sit behind the gear. An answered card stays where it is with "Answered" for a
// moment and is removed afterwards, so the next click hits its target. "Jobs" lists the person's or the team's
// runs; "Pool" the sessions of the person's Workspaces that wait for someone to take them over.

type PanelProps = {
  attention: Attention | null;
  problem: string | null;
  onClose: () => void;
  onRetry?: () => void;
  onDone: (key: string) => void;
  onOpenAgents: () => void;
  footer: CompanionFooterProps;
  watchJob: WatchJob;
  /** Opens a chat thread (the thread of an accepted handover, now the receiver's). */
  onOpenSession?: (sessionId: string) => void;
  isAdmin?: boolean;
  now?: () => number;
  /** How long an answered card says "Answered" before it leaves. */
  answeredMs?: number;
};

type View = "now" | "jobs" | "pool" | "settings";
const VIEWS: { key: Exclude<View, "settings">; label: string }[] = [
  { key: "now", label: "Now" }, { key: "jobs", label: "Jobs" }, { key: "pool", label: "Pool" }];
export const ANSWERED_MS = 1_500;

/** Re-renders every second while a countdown runs, else every 30 s, so relative times never go stale. */
function useNow(fast: boolean, now: () => number): number {
  const [, setTick] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setTick((value) => value + 1), fast ? 1_000 : 30_000);
    return () => clearInterval(timer);
  }, [fast]);
  return now();
}

/** Answered cards held at their place until they leave, even when a reload already dropped them. */
function useHeld(items: AttentionItem[], onDone: (key: string) => void, answeredMs: number) {
  const [held, setHeld] = useState<Record<string, AttentionItem>>({});
  const timers = useRef(new Map<string, ReturnType<typeof setTimeout>>());
  // The key that came before each held card, so it is put back where it stood.
  const before = useRef<Record<string, string | null>>({});
  const doneRef = useRef(onDone);
  doneRef.current = onDone;
  const closed = useRef(false);
  // Closing the panel ends the wait: a card still saying "Answered" is done now, so it cannot come back on reopening.
  useEffect(() => {
    const waiting = timers.current;
    closed.current = false;
    return () => {
      closed.current = true;
      waiting.forEach((timer, key) => { clearTimeout(timer); doneRef.current(key); });
      waiting.clear();
    };
  }, []);
  const answer = useCallback((key: string) => {
    const index = items.findIndex((entry) => entry.key === key);
    if (index < 0 || closed.current) { doneRef.current(key); return; }
    before.current[key] = index > 0 ? items[index - 1].key : null;
    setHeld((current) => ({ ...current, [key]: items[index] }));
    timers.current.set(key, setTimeout(() => {
      timers.current.delete(key);
      setHeld((current) => {
        const { [key]: _gone, ...rest } = current;
        return rest;
      });
      delete before.current[key];
      doneRef.current(key);
    }, answeredMs));
  }, [answeredMs, items]);
  const withHeld = (list: AttentionItem[], belongs: (item: AttentionItem) => boolean) => {
    const result = [...list];
    for (const item of Object.values(held)) {
      if (!belongs(item) || result.some((entry) => entry.key === item.key)) continue;
      const after = before.current[item.key];
      const at = after ? result.findIndex((entry) => entry.key === after) + 1 : 0;
      result.splice(Math.max(0, at), 0, item);
    }
    return result;
  };
  return { held, answer, withHeld, closed };
}

const GEAR = (
  <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8">
    <circle cx="12" cy="12" r="3" />
    <path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1" />
  </svg>
);

/** `stale`: what was loaded before the problem is still shown. */
function LoadProblem({ problem, stale, onRetry }: { problem: string; stale: boolean; onRetry?: () => void }) {
  return (
    <div className="octryx-panel__section" role="status">
      <p className="octryx-panel__hint" data-testid="octryx-problem">{problem}</p>
      {stale ? <p className="octryx-panel__hint" data-testid="octryx-stale">This is what was last loaded.</p> : null}
      {onRetry ? <button type="button" className="admin-panel__action-btn octryx-jobs__back" onClick={onRetry}>Try again</button> : null}
    </div>
  );
}

type SharedSectionProps = Pick<ComponentProps<typeof CompanionSection>, "now" | "held" | "onAnswered" | "onAccepted" | "onOpenChat">;

const isNeeds = (item: AttentionItem) => needsYou([item]).length > 0;
const isProblem = (item: AttentionItem) => problemItems([item]).length > 0;

function NowSections({ attention, withHeld, shared }: {
  attention: Attention; withHeld: ReturnType<typeof useHeld>["withHeld"]; shared: SharedSectionProps;
}) {
  // Each run once, by precedence Needs you > Problems > Running > Done. An answered card stands for its run until it leaves.
  const answeredRuns = new Set(Object.values(shared.held).map((item) => item.runId));
  const groups = nowGroups(attention.items ?? [], (attention.running ?? []).filter((run) => !answeredRuns.has(run.key)));
  return (
    <>
      <CompanionSection title="Needs you" items={withHeld(groups.needs, isNeeds)} runs={groups.waitingRuns}
        empty="Nothing needs you right now." testId="octryx-needs" {...shared} />
      <CompanionSection title="Problems" items={withHeld(groups.problems, isProblem)} runs={groups.problemRuns}
        testId="octryx-problems" {...shared} />
      <CompanionSection title="Running" runs={groups.running} testId="octryx-working" {...shared} />
      {/* The heading names the window: Done keeps three days, Jobs only the last 24 hours. */}
      <CompanionSection title="Done in the last 3 days" items={withHeld(groups.done, isDone)} testId="octryx-done" {...shared} />
    </>
  );
}

export function CompanionPanel({
  attention, problem, onClose, onRetry, onDone, onOpenAgents, footer, watchJob, onOpenSession, isAdmin = false, now = Date.now,
  answeredMs = ANSWERED_MS,
}: PanelProps) {
  const [view, setView] = useState<View>("now");
  const [accepted, setAccepted] = useState<string | null>(null);
  const items = attention?.items ?? [];
  const time = useNow(items.some((item) => item.expiresAt), now);
  const { held, answer, withHeld, closed } = useHeld(items, onDone, answeredMs);
  const onAccepted: Accepted = (sessionId) => {
    if (closed.current) return;
    setAccepted(HANDOVER_ACCEPTED);
    if (sessionId) onOpenSession?.(sessionId);
  };
  const onOpenChat = onOpenSession && ((sessionId: string) => { onClose(); onOpenSession(sessionId); });
  const shared = { now: time, held, onAnswered: answer, onAccepted, onOpenChat };
  const quiet = attention ? quietUntilText(attention.quiet) : "";
  const headerActions = (
    <>
      {quiet ? <span className="octryx-panel__meta" data-testid="octryx-quiet">{quiet}</span> : null}
      <button type="button" className="admin-panel__action-btn octryx-panel__gear" aria-label="Notification settings"
        title="Notification settings" aria-pressed={view === "settings"} data-testid="octryx-settings"
        onClick={() => setView((current) => (current === "settings" ? "now" : "settings"))}>
        {GEAR}
      </button>
    </>
  );
  return (
    <SidePanel title="Octryx" onClose={onClose} size="narrow" testId="octryx-panel" headerActions={headerActions}
      tabs={view === "settings" ? undefined
        : { tabs: VIEWS, value: view, onChange: (key) => setView(key as View), label: "Show", idPrefix: "octryx-view", testId: "octryx-views" }}>
      <div className="octryx-panel__body">
        {view === "settings" ? (
          <>
            <button type="button" className="admin-panel__action-btn octryx-jobs__back" onClick={() => setView("now")}>← Back</button>
            <CompanionFooter {...footer} />
          </>
        ) : null}
        {view === "jobs" ? <CompanionJobs watchJob={watchJob} isAdmin={isAdmin} now={now} /> : null}
        {view === "pool" ? <CompanionPool onOpenSession={onOpenSession} now={now} /> : null}
        {view === "now" ? (
          <>
            {problem ? <LoadProblem problem={problem} stale={Boolean(attention)} onRetry={onRetry} /> : null}
            {!attention && !problem
              ? <p className="octryx-panel__hint" role="status" data-testid="octryx-now-loading">Loading what needs you…</p> : null}
            {accepted ? <p className="octryx-panel__hint" role="status" data-testid="octryx-accepted">{accepted}</p> : null}
            {attention ? <NowSections attention={attention} withHeld={withHeld} shared={shared} /> : null}
            <button type="button" className="admin-panel__action-btn" onClick={onOpenAgents}>Open Agents</button>
          </>
        ) : null}
      </div>
    </SidePanel>
  );
}
