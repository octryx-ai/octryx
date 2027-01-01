import { useEffect, useState } from "react";

import { createAgentCheck, fromConvention, workspaceChecks } from "./agentChecksModel";
import { loadProposal, type CheckProposal } from "./proposedChecksModel";

export type ProposalMode = "view" | "edit" | "reject" | "switch";
export type ProposalAct = (run: () => Promise<CheckProposal>) => Promise<void>;

// One loaded proposal and what is done with it. A successful action shows its answer and returns to the view.
export function useProposedCheck(workspaceId: string, id: string, onChanged: () => void) {
  const [row, setRow] = useState<CheckProposal | null>(null);
  const [mode, setMode] = useState<ProposalMode>("view");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // The name of the agent check made from this convention; the panel puts it into words.
  const [made, setMade] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    void loadProposal(workspaceId, id).then((next) => { if (current) setRow(next); })
      .catch((failure: Error) => { if (current) setError(failure.message); });
    return () => { current = false; };
  }, [workspaceId, id]);

  const act: ProposalAct = async (run) => {
    setBusy(true); setError(null);
    try { setRow(await run()); setMode("view"); setReason(""); onChanged(); } catch (failure) { setError((failure as Error).message); }
    finally { setBusy(false); }
  };
  // The convention's text becomes a proposed agent check.
  const makeAgentCheck = ({ draft }: CheckProposal) => {
    setBusy(true);
    void createAgentCheck(workspaceChecks(workspaceId), fromConvention(draft.summary ?? "", draft.rule?.repository,
      draft.rule?.scope === "workspace")).then((check) => setMade(check.name))
      .catch((failure: Error) => setError(failure.message)).finally(() => setBusy(false));
  };

  return { row, mode, setMode, reason, setReason, busy, error, made, act, makeAgentCheck };
}
