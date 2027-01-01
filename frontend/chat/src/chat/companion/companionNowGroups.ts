import type { Attention, AttentionGroups, AttentionItem, RunningAgent } from "../../features/companion/companionTypes";
import { groupAttention } from "./companionGroups";
import { isStopped } from "./companionJobModel";

/** The attention groups plus the runs that wait or failed without a card of their own. */
export type NowGroups = AttentionGroups & { waitingRuns: RunningAgent[]; problemRuns: RunningAgent[] };

export function nowGroups(items: AttentionItem[], running: RunningAgent[]): NowGroups {
  const groups = groupAttention(items, running);
  const claimed = new Set([...groups.needs, ...groups.problems].map((item) => item.runId));
  // A question can name only its session: its card already stands for that session's run.
  const asked = new Set(groups.needs.map((item) => item.sessionId));
  const waitingRuns = groups.running.filter((run) => run.state === "needs_you" && !(run.sessionId && asked.has(run.sessionId)));
  const problemRuns = running.filter((run) => run.state === "problem" && !claimed.has(run.key) && !isStopped(run));
  const failed = new Set(problemRuns.map((run) => run.key));
  return {
    ...groups, waitingRuns, problemRuns,
    running: groups.running.filter((run) => run.state === "working"),
    done: groups.done.filter((item) => !item.runId || !failed.has(item.runId)),
  };
}

/** The badge: open decisions plus problems, each run once, as the panel lists them. */
export function attentionCount(attention: Attention | null): number {
  if (!attention) return 0;
  const groups = nowGroups(attention.items, attention.running);
  return groups.needs.length + groups.waitingRuns.length + groups.problems.length + groups.problemRuns.length;
}
