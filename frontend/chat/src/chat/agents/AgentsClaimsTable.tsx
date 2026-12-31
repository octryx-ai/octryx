import { formatRelativeTime } from "../../features/format/formatters";
import { workItemHref } from "../../features/agents/agentBoardModel";
import { leaseText } from "../../features/agents/agentBoardLabels";
import type { BoardClaim } from "../../features/agents/agentBoardTypes";
import type { ClaimActions } from "./useAgentsClaims";

// The admin cell of one claim: the two actions, or the in-page confirmation of the one that was chosen.
function ClaimAdminActions({ claim, actions }: { claim: BoardClaim; actions: ClaimActions }) {
  const { confirmId, setConfirmId, handoverId, setHandoverId, busy, setOutcome, handOver, release } = actions;
  return confirmId === claim.id ? (
    <span className="agents-board__confirm" role="group" aria-label="Confirm release">
      Release this claim? The agent's next write gets "claim lost".
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={() => setConfirmId(null)}>Cancel</button>
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--danger" disabled={busy} onClick={() => void release(claim)}>Release now</button>
    </span>
  ) : handoverId === claim.id ? (
    <span className="agents-board__confirm" role="group" aria-label="Confirm hand over now">
      Ask {claim.holder ? `the agent of ${claim.holder.name}` : "the holding agent"} to hand its work over now? It posts a handoff request with the latest handoff; the work state follows at the agent's next step.
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={() => setHandoverId(null)}>Cancel</button>
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={busy} onClick={() => void handOver(claim)}>Request handoff now</button>
    </span>
  ) : (
    <span className="agents-table-actions">
      <button type="button" className="admin-panel__action-btn" onClick={() => { setOutcome(null); setConfirmId(null); setHandoverId(claim.id); }}>Hand over now</button>
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--danger" onClick={() => { setOutcome(null); setConfirmId(claim.id); }}>Release</button>
    </span>
  );
}

type ClaimContext = { projectId: string; now: number; isAdmin: boolean; actions: ClaimActions };

function ClaimRow({ claim, projectId, now, isAdmin, actions }: ClaimContext & { claim: BoardClaim }) {
  return (
    <tr data-testid="agents-claim-row">
      <td>{claim.workItem ? (
        <a href={workItemHref(projectId, claim.workItem.id)}><strong>{claim.workItem.key}</strong>{claim.workItem.title ? <span> {claim.workItem.title}</span> : null}</a>
      ) : "—"}</td>
      <td>{claim.holder ? `Agent of ${claim.holder.name}` : "Unknown agent"}{claim.epoch !== null ? <span className="agents-area__hint"> · epoch {claim.epoch}</span> : null}</td>
      <td data-testid="agents-claim-lease">{leaseText(claim.leaseUntil, now)}</td>
      <td>{claim.paths.length ? claim.paths.map((entry) => <code key={entry} className="agents-board__path">{entry}</code>) : "—"}</td>
      <td>{formatRelativeTime(claim.claimedAt) || "—"}</td>
      {isAdmin ? (
        <td>
          <ClaimAdminActions claim={claim} actions={actions} />
        </td>
      ) : null}
    </tr>
  );
}

export function AgentsClaimsTable({ items, ...context }: ClaimContext & { items: BoardClaim[] }) {
  return (
    <div className="work-table-wrap">
      <table className="work-table" data-testid="agents-claims-table">
        <thead><tr><th>Work item</th><th>Holder</th><th>Lease</th><th>Paths</th><th>Claimed</th>{context.isAdmin ? <th>Admin</th> : null}</tr></thead>
        <tbody>
          {items.map((claim) => <ClaimRow key={claim.id} claim={claim} {...context} />)}
        </tbody>
      </table>
    </div>
  );
}
