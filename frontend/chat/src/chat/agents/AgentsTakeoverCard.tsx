import { useState } from "react";

import { boardActionErrorText } from "../../features/agents/agentBoardModel";
import type { BoardViewer, BoardWorkItem } from "../../features/agents/agentBoardTypes";
import { requestActionNeededRefresh } from "./actionNeededRefresh";
import { confirmTakeover, declineTakeover } from "./agentBoardApi";
import type { Takeover } from "./agentHandoffTypes";
import { TAKEOVER_STATUS_LABEL, expiryText, handsToAgent, mayDecideTakeover, partyLabel } from "./agentHandoffView";

type Decision = "confirm" | "decline";

function outcomeText(action: Decision, takeover: Takeover, itemLabel: string): string {
  if (action === "decline") return `Declined: ${partyLabel(takeover.from)} keeps ${itemLabel}.`;
  return handsToAgent(takeover)
    ? `Confirmed: ${partyLabel(takeover.to)} now holds ${itemLabel}.`
    : `Confirmed: the claim on ${itemLabel} is released; ${partyLabel(takeover.to)}'s agent claims it next.`;
}

function questionText(action: Decision, takeover: Takeover, itemLabel: string): string {
  if (action === "decline") return `Decline? ${partyLabel(takeover.from)} keeps ${itemLabel}.`;
  return handsToAgent(takeover)
    ? `Move the claim on ${itemLabel} to ${partyLabel(takeover.to)}? The current holder's next write gets "claim lost".`
    : `Release the claim on ${itemLabel} so ${partyLabel(takeover.to)}'s agent can claim it? The current holder's next write gets "claim lost".`;
}

function useTakeoverDecision(takeover: Takeover, itemLabel: string, onDecided: (outcome: string) => void) {
  const [confirming, setConfirming] = useState<Decision | null>(null);
  const [busy, setBusy] = useState(false);
  const [refusal, setRefusal] = useState<string | null>(null);

  const choose = (action: Decision) => {
    setRefusal(null);
    setConfirming(action);
  };
  const decide = async (action: Decision) => {
    setBusy(true);
    setRefusal(null);
    try {
      await (action === "confirm" ? confirmTakeover(takeover.id) : declineTakeover(takeover.id));
      setConfirming(null);
      onDecided(outcomeText(action, takeover, itemLabel));
      requestActionNeededRefresh();
    } catch (error) {
      setRefusal(boardActionErrorText(error));
    } finally {
      setBusy(false);
    }
  };
  return { confirming, busy, refusal, choose, cancel: () => setConfirming(null), decide };
}

function TakeoverConfirmation({ action, question, busy, onCancel, onDecide }: {
  action: Decision;
  question: string;
  busy: boolean;
  onCancel: () => void;
  onDecide: () => void;
}) {
  const confirm = action === "confirm";
  return (
    <span className="agents-board__confirm" role="group" aria-label={confirm ? "Confirm takeover" : "Confirm decline"}>
      {question}
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={onCancel}>Cancel</button>
      <button type="button" className={`admin-panel__action-btn ${confirm ? "admin-panel__action-btn--primary" : "admin-panel__action-btn--danger"}`}
        disabled={busy} onClick={onDecide}>
        {confirm ? "Confirm now" : "Decline now"}
      </button>
    </span>
  );
}

// One pending takeover: who asks, the item, the reason and the expiry, decided after an in-page confirmation.
export function AgentsTakeoverCard({ takeover, viewer, focused, onDecided, onOpenHandoff }: {
  takeover: Takeover;
  viewer: BoardViewer | null;
  focused: boolean;
  onDecided: (outcome: string) => void;
  onOpenHandoff: (workItem: BoardWorkItem, version: number | null) => void;
}) {
  const item = takeover.workItem;
  const itemLabel = item?.key || item?.title || "the work item";
  const { confirming, busy, refusal, choose, cancel, decide } = useTakeoverDecision(takeover, itemLabel, onDecided);
  const canDecide = mayDecideTakeover(takeover, viewer);

  return (
    <article className={`admin-panel__subcard agents-board__message${focused ? " is-focused" : ""}`} data-testid="agents-takeover" data-takeover-id={takeover.id}>
      <header className="agents-board__meta">
        <span className="work-badge work-badge--attention">{TAKEOVER_STATUS_LABEL[takeover.status]}</span>
        <strong data-testid="agents-takeover-summary">Takeover of {itemLabel}: from {partyLabel(takeover.from)} to {partyLabel(takeover.to)}</strong>
        <span className="agents-board__time" data-testid="agents-takeover-expiry">{expiryText(takeover.expiresAt)}</span>
      </header>
      {takeover.reason ? <p className="agents-board__body" data-testid="agents-takeover-reason">{takeover.reason}</p> : null}
      <footer className="agents-board__meta agents-board__footer">
        {item ? (
          <button type="button" className="admin-panel__action-btn" onClick={() => onOpenHandoff(item, takeover.handoff?.version ?? null)}>
            {takeover.handoff ? `Read handoff v${takeover.handoff.version ?? "?"}` : "Read handoff"}
          </button>
        ) : null}
        {canDecide && !confirming ? (
          <>
            <button type="button" className="admin-panel__action-btn" onClick={() => choose("decline")}>Decline</button>
            <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" onClick={() => choose("confirm")}>Confirm takeover</button>
          </>
        ) : null}
        {confirming ? (
          <TakeoverConfirmation action={confirming} question={questionText(confirming, takeover, itemLabel)} busy={busy}
            onCancel={cancel} onDecide={() => void decide(confirming)} />
        ) : null}
      </footer>
      {refusal ? <p className="work-area__error" role="alert" data-testid="agents-takeover-refusal">{refusal}</p> : null}
    </article>
  );
}
