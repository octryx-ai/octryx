// The state of the claims view: the Workspace's claims, kept fresh by polling, and the admin's actions on one claim.
import { useCallback, useState } from "react";

import { requestActionNeededRefresh } from "./actionNeededRefresh";
import { handOverNow, loadClaims, releaseClaim } from "./agentBoardApi";
import { boardActionErrorText, boardLoadErrorText, readClaims, readViewer } from "../../features/agents/agentBoardModel";
import type { BoardClaim } from "../../features/agents/agentBoardTypes";
import { useVisiblePolling } from "./useVisiblePolling";

export function useClaimList(projectId: string, pollMs: number) {
  const [claims, setClaims] = useState<{ projectId: string; items: BoardClaim[]; canAdmin: boolean } | null>(null);
  const [problem, setProblem] = useState<{ projectId: string; text: string } | null>(null);

  const load = useCallback((isCurrent: () => boolean) => {
    void loadClaims(projectId).then((payload) => {
      if (!isCurrent()) return;
      const items = readClaims(payload);
      if (items === null) setProblem({ projectId, text: "The server's answer was not a list of claims." });
      else { setProblem(null); setClaims({ projectId, items, canAdmin: readViewer(payload)?.canAdmin === true }); }
    }).catch((error) => {
      if (isCurrent()) setProblem({ projectId, text: boardLoadErrorText(error, "claims") });
    });
  }, [projectId]);
  useVisiblePolling(load, projectId, pollMs);

  return {
    items: claims?.projectId === projectId ? claims.items : null,
    isAdmin: claims?.projectId === projectId && claims.canAdmin,
    problemText: problem?.projectId === projectId ? problem.text : null,
    load,
  };
}

// When the answer's `viewer.can_admin` is true (D-F1), a stale claim may be released after an in-page confirmation;
// the server authorizes it.
export function useClaimActions(load: (isCurrent: () => boolean) => void) {
  const [confirmId, setConfirmId] = useState<string | null>(null);
  // Freeze 3c: "Hand over now" has its own in-page confirmation.
  const [handoverId, setHandoverId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<{ ok: boolean; text: string } | null>(null);

  const handOver = async (claim: BoardClaim) => {
    setBusy(true);
    setOutcome(null);
    try {
      const answer = await handOverNow(claim.id) as { session_asked?: unknown } | null;
      const item = claim.workItem?.key || "the work item";
      setOutcome({ ok: true, text: answer?.session_asked === true
        ? `Handoff requested for ${item}: the holder's agent hands its work over at its next step.`
        : `Handoff requested for ${item}: the request is posted; the holder is not a launcher session, so its work state is not collected automatically.` });
      setHandoverId(null);
      load(() => true);
      requestActionNeededRefresh();
    } catch (error) {
      setOutcome({ ok: false, text: boardActionErrorText(error) });
    } finally {
      setBusy(false);
    }
  };

  const release = async (claim: BoardClaim) => {
    setBusy(true);
    setOutcome(null);
    try {
      await releaseClaim(claim.id);
      setOutcome({ ok: true, text: `The claim on ${claim.workItem?.key || "the work item"} was released.` });
      setConfirmId(null);
      load(() => true);
      requestActionNeededRefresh();
    } catch (error) {
      setOutcome({ ok: false, text: boardActionErrorText(error) });
    } finally {
      setBusy(false);
    }
  };

  return { confirmId, setConfirmId, handoverId, setHandoverId, busy, outcome, setOutcome, handOver, release };
}

export type ClaimActions = ReturnType<typeof useClaimActions>;
