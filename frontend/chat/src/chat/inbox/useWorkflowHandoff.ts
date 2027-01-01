// The state of one opened handoff: the current offer, the receiver's choice and what the server answered.
import { useRef, useState } from "react";

import {
  answerHandoff, loadHandoffOffer, type HandoffAction, type HandoffOffer, type HandoffResult,
} from "./workflowHandoffApi";

export function useWorkflowHandoff(handoffId: string) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [offer, setOffer] = useState<HandoffOffer | null>(null);
  const [server, setServer] = useState(false);
  const [reason, setReason] = useState("");
  const [problem, setProblem] = useState("");
  const [result, setResult] = useState<HandoffResult | null>(null);
  const pending = useRef(false);

  async function load() {
    setOffer(null); setServer(false); setReason(""); setResult(null);
    try {
      const current = await loadHandoffOffer(handoffId);
      if (!current) { setProblem("The current handoff is unavailable."); return; }
      setOffer(current);
    } catch { setProblem("The current handoff is unavailable or you no longer have access."); }
  }

  async function show() {
    if (pending.current) return;
    pending.current = true; setBusy(true); setOpen(true); setProblem("");
    try { await load(); } finally { pending.current = false; setBusy(false); }
  }

  async function choose(action: HandoffAction) {
    if (!offer || offer.state !== "offered" || pending.current || result
        || (action === "accept" ? !server : !reason.trim())) return;
    pending.current = true; setBusy(true); setProblem("");
    try {
      setResult(await answerHandoff(handoffId, offer, action, reason));
      setOffer(null);
    } catch {
      setProblem("The action was refused. Review the current offer before acting again.");
      await load();
    } finally { pending.current = false; setBusy(false); }
  }

  return { open, setOpen, busy, offer, server, setServer, reason, setReason, problem, result, show, choose };
}
