import { useCallback, useState } from "react";

import { boardLoadErrorText, readViewer } from "../../features/agents/agentBoardModel";
import type { BoardViewer } from "../../features/agents/agentBoardTypes";
import { loadHandoffs, loadTakeovers } from "./agentBoardApi";
import { readHandoffs, readTakeovers } from "./agentHandoffModel";
import type { Handoff, Takeover } from "./agentHandoffTypes";
import { useVisiblePolling } from "./useVisiblePolling";

export type HandoffListing = { projectId: string; takeovers: Takeover[]; recent: Takeover[]; handoffs: Handoff[]; viewer: BoardViewer | null };

type ListingPayloads = { pending: unknown; handoffs: unknown; confirmed: unknown; cancelled: unknown };

// The status is checked here too, so each list holds only its own status whatever the server sends.
function readListing(projectId: string, payloads: ListingPayloads): HandoffListing | null {
  const takeovers = readTakeovers(payloads.pending)?.filter((entry) => entry.status === "pending") ?? null;
  const recent = [
    ...(readTakeovers(payloads.confirmed) ?? []).filter((entry) => entry.status === "confirmed"),
    ...(readTakeovers(payloads.cancelled) ?? []).filter((entry) => entry.status === "cancelled"),
  ].sort((a, b) => (b.decidedAt ?? b.createdAt ?? "").localeCompare(a.decidedAt ?? a.createdAt ?? ""));
  const handoffs = readHandoffs(payloads.handoffs);
  if (takeovers === null || handoffs === null) return null;
  return { projectId, takeovers, recent, handoffs, viewer: readViewer(payloads.pending) ?? readViewer(payloads.handoffs) };
}

/** The Workspace's takeovers and handoffs, polled while visible; `current` is null until this Workspace's list is loaded. */
export function useAgentHandoffListing(projectId: string, pollMs: number) {
  const [listing, setListing] = useState<HandoffListing | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  const load = useCallback((isCurrent: () => boolean) => {
    // Confirmed takeovers (automatic ones read "Handed over automatically") load alongside; when they cannot
    // be loaded the pending ones still show.
    void Promise.all([
      loadTakeovers(projectId, "pending"), loadHandoffs(projectId), loadTakeovers(projectId, "confirmed").catch(() => null),
      // A takeover whose claim changed before a decision is cancelled; it is listed with the reason.
      loadTakeovers(projectId, "cancelled").catch(() => null),
    ]).then(([pending, handoffs, confirmed, cancelled]) => {
      if (!isCurrent()) return;
      const next = readListing(projectId, { pending, handoffs, confirmed, cancelled });
      if (!next) {
        setProblem("The server's answer was not a list of takeovers and handoffs.");
        return;
      }
      setProblem(null);
      setListing(next);
    }).catch((error) => {
      if (isCurrent()) setProblem(boardLoadErrorText(error, "takeovers and handoffs"));
    });
  }, [projectId]);
  useVisiblePolling(load, projectId, pollMs);

  return { current: listing?.projectId === projectId ? listing : null, problem, load };
}
