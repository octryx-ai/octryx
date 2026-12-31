import { formatRelativeTime } from "../../features/format/formatters";
import type { BoardWorkItem } from "../../features/agents/agentBoardTypes";
import type { Handoff, Takeover } from "./agentHandoffTypes";
import { TAKEOVER_STATUS_LABEL, decisionLabel, partyLabel, snapshotLines } from "./agentHandoffView";

function decisionTone(takeover: Takeover): string {
  if (takeover.status === "cancelled") return "neutral";
  return takeover.decidedBy?.kind === "system" ? "attention" : "active";
}

// Confirmed and cancelled takeovers, newest first; an automatic one lists the state it was decided on.
export function RecentTakeovers({ takeovers, focusTakeoverId }: { takeovers: Takeover[]; focusTakeoverId: string | null }) {
  return (
    <div className="agents-board" data-testid="agents-recent-takeovers">
      <h3 className="agents-area__subsection-title">Recent takeovers</h3>
      {takeovers.map((takeover) => (
        <article key={takeover.id} data-testid="agents-recent-takeover" data-takeover-id={takeover.id}
          className={`admin-panel__subcard agents-board__message${takeover.id === focusTakeoverId ? " is-focused" : ""}`}>
          <header className="agents-board__meta">
            <span className={`work-badge work-badge--${decisionTone(takeover)}`}
              data-testid="agents-recent-decision">{decisionLabel(takeover) || TAKEOVER_STATUS_LABEL[takeover.status]}</span>
            <strong>{takeover.workItem?.key || "Work item"}: from {partyLabel(takeover.from)} to {partyLabel(takeover.to)}</strong>
            <span className="agents-board__time">{formatRelativeTime(takeover.decidedAt) || ""}</span>
          </header>
          {takeover.decidedBy?.kind === "system" ? (
            <ul className="agents-handoff-policy__snapshot" data-testid="agents-recent-snapshot">
              {snapshotLines(takeover).map((line) => <li key={line}>{line}</li>)}
            </ul>
          ) : null}
        </article>
      ))}
    </div>
  );
}

function handoffAuthor(handoff: Handoff): string {
  if (!handoff.author) return "—";
  return handoff.authorType === "human" ? handoff.author.name : `Agent of ${handoff.author.name}`;
}

export function HandoffsTable({ handoffs, onOpenHandoff }: {
  handoffs: Handoff[];
  onOpenHandoff: (workItem: BoardWorkItem, version: number | null) => void;
}) {
  return (
    <div className="work-table-wrap">
      <table className="work-table" data-testid="agents-handoffs-table">
        <thead><tr><th>Work item</th><th>Latest version</th><th>Written by</th><th>When</th><th /></tr></thead>
        <tbody>
          {handoffs.map((handoff) => (
            <tr key={handoff.id} data-testid="agents-handoff-row">
              <td>{handoff.workItem ? <><strong>{handoff.workItem.key}</strong>{handoff.workItem.title ? <span> {handoff.workItem.title}</span> : null}</> : "—"}</td>
              <td>v{handoff.version ?? "?"}</td>
              <td>{handoffAuthor(handoff)}</td>
              <td>{formatRelativeTime(handoff.createdAt) || "—"}</td>
              <td>{handoff.workItem ? (
                <button type="button" className="admin-panel__action-btn"
                  onClick={() => handoff.workItem && onOpenHandoff(handoff.workItem, null)}>Open handoff</button>
              ) : null}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
