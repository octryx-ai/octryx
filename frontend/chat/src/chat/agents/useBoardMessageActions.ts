// The actions of one board message: answering its request and redacting it, with the note, busy state and outcome.
import { useState } from "react";

import { boardActionErrorText } from "../../features/agents/agentBoardModel";
import { requestActionNeededRefresh } from "./actionNeededRefresh";
import { postDecision, redactMessage } from "./agentBoardApi";

export function useBoardMessageActions(messageId: string, onChanged: () => void) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmRedact, setConfirmRedact] = useState(false);
  const [outcome, setOutcome] = useState<{ ok: boolean; text: string } | null>(null);

  const act = async (run: () => Promise<unknown>, done: string) => {
    setBusy(true);
    setOutcome(null);
    try {
      await run();
      setOutcome({ ok: true, text: done });
      setConfirmRedact(false);
      onChanged();
      requestActionNeededRefresh();
    } catch (error) {
      setOutcome({ ok: false, text: boardActionErrorText(error) });
    } finally {
      setBusy(false);
    }
  };
  const decide = (option: string | null) => {
    const text = note.trim();
    void act(() => postDecision(messageId, { ...(option ? { option } : {}), ...(text ? { text } : {}) }), "Your decision was posted.");
  };
  const redact = () => void act(() => redactMessage(messageId), "The message was redacted.");

  return { note, setNote, busy, confirmRedact, setConfirmRedact, outcome, decide, redact };
}
