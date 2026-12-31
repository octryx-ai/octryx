// A button whose action takes something away: it asks first, in words that name what is lost. Focus goes to the safe
// answer and back to the button, and Escape keeps things as they are.
import { useEffect, useRef, useState } from "react";

type ConfirmActionProps = {
  label: string; question: string; confirm: string; keep: string; onConfirm: () => void;
  confirmTestId?: string; describe?: string; busy: boolean;
};

export function ConfirmAction({ label, question, confirm, keep, onConfirm, confirmTestId, describe, busy }: ConfirmActionProps) {
  const [asking, setAsking] = useState(false);
  const wasAsking = useRef(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const safe = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (asking) safe.current?.focus();
    else if (wasAsking.current) trigger.current?.focus();
    wasAsking.current = asking;
  }, [asking]);
  if (!asking) {
    return (
      <button ref={trigger} type="button" className="work-area__button" aria-label={describe} aria-disabled={busy || undefined}
        onClick={() => { if (!busy) setAsking(true); }}>{label}</button>
    );
  }
  return (
    <div className="work-flows__confirm" role="group" aria-label={question}
      onKeyDown={(event) => { if (event.key === "Escape") { event.stopPropagation(); setAsking(false); } }}>
      <p>{question}</p>
      <div className="work-flows__actions">
        <button type="button" className="work-area__button work-area__button--danger" data-testid={confirmTestId} disabled={busy}
          onClick={() => { setAsking(false); onConfirm(); }}>{confirm}</button>
        <button ref={safe} type="button" className="work-area__button" onClick={() => setAsking(false)}>{keep}</button>
      </div>
    </div>
  );
}
