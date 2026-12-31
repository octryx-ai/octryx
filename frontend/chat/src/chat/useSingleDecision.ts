import { useRef, useSyncExternalStore } from "react";

import type { ApprovalSummary } from "../chatDecisionTypes";
import type { ApprovalDecisionKind } from "../features/approval/approvalCardActions";

export type DecisionHandler = (approval: ApprovalSummary, decision: ApprovalDecisionKind) => Promise<void> | void;

const REPEAT_CLICK_MS = 1000;

// Kept outside the card: the virtualized timeline unmounts a card that scrolls out of view.
const inFlight = new Set<string>();
const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function setInFlight(approvalId: string, busy: boolean) {
  if (busy) inFlight.add(approvalId);
  else inFlight.delete(approvalId);
  listeners.forEach((listener) => listener());
}

/** Sends one decision per approval: locked while its request runs, and against a double click. */
export function useSingleDecision(approvalId: string, onDecision: DecisionHandler) {
  const last = useRef({ id: "", at: 0 });
  const deciding = useSyncExternalStore(subscribe, () => inFlight.has(approvalId), () => false);

  const decide = (approval: ApprovalSummary, decision: ApprovalDecisionKind): void => {
    const now = Date.now();
    if (inFlight.has(approval.id)) return;
    if (last.current.id === approval.id && now - last.current.at < REPEAT_CLICK_MS) return;
    last.current = { id: approval.id, at: now };
    const request = onDecision(approval, decision);
    if (!(request instanceof Promise)) return;
    setInFlight(approval.id, true);
    void request.finally(() => setInFlight(approval.id, false));
  };

  return { deciding, decide };
}
