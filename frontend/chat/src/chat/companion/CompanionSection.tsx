import { RUN_STATE_LABEL, humanize, pausedSentence, runStatePhrase, targetPhrase } from "../../features/companion/companionLabels";
import type { AttentionItem, RunningAgent } from "../../features/companion/companionTypes";
import { ItemCard, type Accepted } from "./CompanionItemCard";

function runMeta(run: RunningAgent): string {
  const paused = run.state === "problem" && run.status.toLowerCase() === "paused" && run.pauseReason;
  const phrase = paused ? pausedSentence(run.pauseReason)
    : runStatePhrase(run.status, run.currentNode, run.waitingKind, RUN_STATE_LABEL[run.state], run.pauseReason);
  const step = phrase === "Waiting for merge" ? "" : humanize(run.currentNode);
  const place = run.target?.deviceName
    ? `on ${run.target.deviceName}${run.target.online === false ? " · offline" : ""}` : targetPhrase(run.target);
  return [phrase, step, place].filter(Boolean).join(" · ");
}

function RunCard({ run, onOpenChat }: { run: RunningAgent; onOpenChat?: (sessionId: string) => void }) {
  const { sessionId } = run;
  return (
    <li className={`octryx-panel__run octryx-panel__run--${run.state}`} data-testid="octryx-run">
      <strong className="octryx-panel__item-title">{run.label}</strong>
      <span className="octryx-panel__meta">{runMeta(run)}</span>
      {sessionId && onOpenChat ? (
        <div className="octryx-panel__buttons">
          <button type="button" className="admin-panel__action-btn" aria-label={`Open chat: ${run.label}`}
            data-testid="octryx-run-open" onClick={() => onOpenChat(sessionId)}>
            Open chat
          </button>
        </div>
      ) : null}
    </li>
  );
}

/** One group of Now: the cards the person can answer, then the runs that have no card. */
export function CompanionSection({ title, items = [], runs = [], empty, testId, held, onOpenChat, ...rest }: {
  title: string; items?: AttentionItem[]; runs?: RunningAgent[]; empty?: string; testId: string; now: number;
  held: Record<string, AttentionItem>; onAnswered: (key: string) => void; onAccepted: Accepted;
  onOpenChat?: (sessionId: string) => void;
}) {
  const filled = items.length + runs.length > 0;
  if (!filled && !empty) return null;
  const open = items.filter((item) => !held[item.key]).length + runs.length;
  return (
    <section className="octryx-panel__section" aria-label={title} data-testid={testId}>
      <h3 className="octryx-panel__heading">{title}{open ? ` (${open})` : ""}</h3>
      {filled ? (
        <ul className="octryx-panel__list">
          {items.map((item) => <ItemCard key={item.key} item={item} answered={Boolean(held[item.key])} {...rest} />)}
          {runs.map((run) => <RunCard key={`run-card:${run.key}`} run={run} onOpenChat={onOpenChat} />)}
        </ul>
      ) : <p className="octryx-panel__hint">{empty}</p>}
    </section>
  );
}
