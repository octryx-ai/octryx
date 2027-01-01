import { useId, useRef, useState } from "react";
import type { FormEvent } from "react";
import { useLocale } from "../../../../i18n/index";
import { KnowledgeNotice } from "../KnowledgeNotice";
import { accessLost, failureText } from "./useVerificationQueue";
import { verificationApi } from "./verificationApi";
import type { VerificationCheckState } from "./verificationApi";
import { verificationCopy } from "./verificationCopy";
import { earliestValidUntil, isFutureDay } from "./verificationModel";

/** Renewing needs the person's own confirmation and a new validity date; neither is filled in for them. */
export function VerificationRenewForm({ disabled, onRenew }: { disabled: boolean; onRenew: (validUntil: string) => void }) {
  const copy = verificationCopy(useLocale());
  const hintId = useId();
  const [validUntil, setValidUntil] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const validDate = isFutureDay(validUntil, new Date());
  const wrongDate = validUntil !== "" && !validDate;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!disabled && confirmed && isFutureDay(validUntil, new Date())) onRenew(validUntil);
  };
  return (
    <form className="knowledge-page__block" onSubmit={submit} data-testid="verification-renew">
      <h3 className="knowledge-page__subtitle">{copy.renewTitle}</h3>
      <label className="admin-panel__checkbox">
        <input type="checkbox" checked={confirmed} disabled={disabled} onChange={(event) => setConfirmed(event.target.checked)} />
        <span>{copy.renewConfirm}</span>
      </label>
      <div className="knowledge-page__filters">
        <label className="admin-panel__field"><span>{copy.validUntil}</span>
          <input type="date" className="admin-panel__input" required value={validUntil} min={earliestValidUntil(new Date())} disabled={disabled}
            aria-invalid={wrongDate} aria-describedby={hintId} onChange={(event) => setValidUntil(event.target.value)} />
        </label>
        <button type="submit" className="admin-panel__action-btn admin-panel__action-btn--primary"
          disabled={disabled || !confirmed || !validDate}>{copy.renew}</button>
      </div>
      <p id={hintId} className={wrongDate ? "admin-panel__error" : "admin-panel__note"}>{copy.futureDate}</p>
    </form>
  );
}

/** Compares a pasted answer with the correction. A result only ever belongs to the text that is shown. */
export function VerificationCheckForm({ workspaceId, caseId, onLost }: {
  workspaceId: string; caseId: string; onLost: (problem: string) => void;
}) {
  const copy = verificationCopy(useLocale());
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<VerificationCheckState | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const latest = useRef(0);

  const reset = () => {
    latest.current += 1;
    setResult(null);
    setProblem(null);
    setBusy(false);
  };
  const run = async (event: FormEvent) => {
    event.preventDefault();
    if (busy || !answer.trim()) return;
    reset();
    const turn = latest.current;
    setBusy(true);
    try {
      const { state } = await verificationApi.check(workspaceId, caseId, answer);
      if (turn === latest.current) setResult(state);
    } catch (err) {
      if (accessLost(err)) onLost(failureText(err));
      else if (turn === latest.current) setProblem(failureText(err));
    } finally {
      if (turn === latest.current) setBusy(false);
    }
  };

  return (
    <form className="knowledge-page__block" onSubmit={(event) => void run(event)} data-testid="verification-check">
      <h3 className="knowledge-page__subtitle">{copy.checkTitle}</h3>
      <p className="knowledge-page__text">{copy.checkHint}</p>
      <label className="admin-panel__field"><span>{copy.answer}</span>
        <textarea className="admin-panel__input" rows={4} value={answer}
          onChange={(event) => { reset(); setAnswer(event.target.value); }} />
      </label>
      <div className="phase20-sources__actions">
        <button type="submit" className="admin-panel__action-btn" disabled={busy || !answer.trim()}>{busy ? copy.checking : copy.check}</button>
      </div>
      {result ? <KnowledgeNotice notice={{ error: result === "contradicted", text: copy.checkResult(result) }} /> : null}
      {problem ? <KnowledgeNotice notice={{ error: true, text: problem }} /> : null}
    </form>
  );
}
