import { useEffect, useState } from "react";

import { readClaims } from "../../features/agents/agentBoardModel";
import type { BoardWorkItem } from "../../features/agents/agentBoardTypes";
import { loadClaims } from "./agentBoardApi";
import { HANDOFF_POLL_MS } from "./agentHandoffView";
import { HandoffsTable, RecentTakeovers } from "./AgentsHandoffLists";
import { AgentsHandoffViewer } from "./AgentsHandoffViewer";
import { AgentsTakeoverCard } from "./AgentsTakeoverCard";
import { useAgentHandoffListing, type HandoffListing } from "./useAgentHandoffListing";

type AgentsHandoffsProps = {
  projectId: string;
  focusTakeoverId?: string | null;
  focusWorkItemId?: string | null;
  // An `available_handoff` notification link names the holder's claim; its work item's handoff opens.
  focusClaimId?: string | null;
  pollMs?: number;
};

// The handoff open in the viewer: chosen on the page, or named by a notification link.
function useOpenHandoff(projectId: string, current: HandoffListing | null, focusWorkItemId: string | null, focusClaimId: string | null) {
  const [open, setOpen] = useState<{ workItem: BoardWorkItem; version: number | null } | null>(null);
  const [focusOpened, setFocusOpened] = useState(false);

  useEffect(() => {
    if (!focusClaimId) return undefined;
    let live = true;
    loadClaims(projectId).then((payload) => {
      const workItem = (readClaims(payload) ?? []).find((claim) => claim.id === focusClaimId)?.workItem;
      if (live && workItem) setOpen({ workItem, version: null });
    }).catch(() => undefined);
    return () => { live = false; };
  }, [projectId, focusClaimId]);
  // A bell or notification link to an item opens its handoff once, as soon as the item is known.
  useEffect(() => {
    if (!current || !focusWorkItemId || focusOpened) return;
    const known = current.handoffs.find((entry) => entry.workItem?.id === focusWorkItemId)?.workItem
      ?? current.takeovers.find((entry) => entry.workItem?.id === focusWorkItemId)?.workItem;
    setFocusOpened(true);
    if (known) setOpen({ workItem: known, version: null });
  }, [current, focusWorkItemId, focusOpened]);

  return {
    open,
    openHandoff: (workItem: BoardWorkItem, version: number | null) => setOpen({ workItem, version }),
    closeHandoff: () => setOpen(null),
  };
}

// "Handoffs and takeovers" in Agents → Claims and handoffs. The receiving user or an admin confirms or declines a
// pending takeover in the page (never only through the agent), each after an in-page confirmation. Every item's
// structured handoff opens in the viewer. Polls every 10 s while visible.
export function AgentsHandoffs({ projectId, focusTakeoverId = null, focusWorkItemId = null, focusClaimId = null, pollMs = HANDOFF_POLL_MS }: AgentsHandoffsProps) {
  // A decided takeover leaves the pending list on the next load, so its outcome is kept here, not in its card.
  const [decided, setDecided] = useState<string | null>(null);
  const { current, problem, load } = useAgentHandoffListing(projectId, pollMs);
  const { open, openHandoff, closeHandoff } = useOpenHandoff(projectId, current, focusWorkItemId, focusClaimId);

  return (
    <section className="admin-panel__card agents-board" aria-label="Handoffs and takeovers" data-testid="agents-handoffs">
      <div className="admin-panel__section-header"><h2 className="agents-area__section-title">Handoffs and takeovers</h2></div>
      {decided ? <p className="agents-area__hint" role="status" data-testid="agents-takeover-decided">{decided}</p> : null}
      {problem ? <p className="work-area__error" role="alert" data-testid="agents-handoffs-error">{problem}</p>
        : !current ? <p className="agents-area__hint" role="status">Loading takeovers and handoffs…</p>
          : (
            <>
              {current.takeovers.length ? current.takeovers.map((takeover) => (
                <AgentsTakeoverCard key={takeover.id} takeover={takeover} viewer={current.viewer} focused={takeover.id === focusTakeoverId}
                  onDecided={(textValue) => { setDecided(textValue); load(() => true); }} onOpenHandoff={openHandoff} />
              )) : <p className="admin-panel__empty-state" data-testid="agents-takeovers-empty">No takeover is waiting for a confirmation.</p>}
              {current.recent.length ? <RecentTakeovers takeovers={current.recent} focusTakeoverId={focusTakeoverId} /> : null}
              {current.handoffs.length ? <HandoffsTable handoffs={current.handoffs} onOpenHandoff={openHandoff} />
                : <p className="admin-panel__empty-state" data-testid="agents-handoffs-empty">No handoff has been written in this Workspace yet.</p>}
            </>
          )}
      {open ? (
        <AgentsHandoffViewer key={`${open.workItem.id}|${open.version ?? "latest"}`} projectId={projectId}
          workItem={open.workItem} version={open.version} onClose={closeHandoff} />
      ) : null}
    </section>
  );
}
