import { useEffect, useState } from "react";

import { BOARD_POLL_MS } from "../../features/agents/agentBoardModel";
import { AgentsClaimsTable } from "./AgentsClaimsTable";
import { useClaimActions, useClaimList } from "./useAgentsClaims";

// The "Claims and handoffs" view: the Workspace's active work claims with holder, lease countdown and declared paths.
// Pending takeovers and the structured handoffs are the next subsection (AgentsHandoffs).
export function AgentsClaims({ projectId, pollMs = BOARD_POLL_MS }: { projectId: string; pollMs?: number }) {
  const { items, isAdmin, problemText, load } = useClaimList(projectId, pollMs);
  const actions = useClaimActions(load);
  const { outcome } = actions;
  const [now, setNow] = useState(() => Date.now());

  // The lease countdown ticks once a second.
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  return (
    <section className="admin-panel__card agents-board" aria-label="Claims and handoffs" data-testid="agents-claims">
      <div className="admin-panel__section-header"><h2 className="agents-area__section-title">Claims</h2></div>
      <p className="agents-area__hint">Active work claims. Takeover requests wait below for a confirmation; their board posts are on the message board.</p>
      {outcome ? <p className={outcome.ok ? "agents-area__hint" : "work-area__error"} role={outcome.ok ? "status" : "alert"}
        data-testid="agents-claims-outcome">{outcome.text}</p> : null}
      {problemText !== null ? <p className="work-area__error" role="alert" data-testid="agents-claims-error">{problemText}</p>
        : items === null ? <p className="agents-area__hint" role="status">Loading the claims…</p>
          : !items.length ? <p className="admin-panel__empty-state" data-testid="agents-claims-empty">No work item is claimed in this Workspace.</p>
            : <AgentsClaimsTable items={items} projectId={projectId} now={now} isAdmin={isAdmin} actions={actions} />}
    </section>
  );
}
