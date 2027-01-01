import { useState } from "react";
import type { FormEvent } from "react";

import { text, useLocale } from "../../i18n/index";
import type { Locale } from "../../i18n/index";
import { StatusLabel } from "../../layout/StatusLabel";
import type { StatusTone } from "../../layout/StatusLabel";
import { readablePassage } from "./answerPassages";
import { EvidenceSnippet, StepHeading } from "./CorrectionParts";
import { categoryText, correctionStateText } from "./correctionModel";
import type { CheckState, Correction, CorrectionsApi } from "./correctionsApi";
import { useEvidence } from "./useAnswerCorrections";

const CHECK_TONES: Record<CheckState, StatusTone> = { matched: "success", contradicted: "problem", inconclusive: "attention" };

function checkText(locale: Locale, state: CheckState): string {
  if (state === "matched") return text(locale, "Matches the correction", "Stimmt mit der Korrektur überein");
  if (state === "contradicted") return text(locale, "Contradicts the correction", "Widerspricht der Korrektur");
  return text(locale, "Inconclusive: check it yourself", "Nicht eindeutig: bitte selbst prüfen");
}

function CandidateCheck({ disabled, onCheck }: { disabled: boolean; onCheck: (answer: string) => Promise<CheckState | null> }) {
  const locale = useLocale();
  const [answer, setAnswer] = useState("");
  const [result, setResult] = useState<CheckState | null>(null);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (disabled || !answer.trim()) return;
    setResult(null);
    setResult(await onCheck(answer));
  };
  return (
    <form className="answer-correction__form" onSubmit={(event) => void submit(event)}>
      <label className="admin-panel__field">
        <span>{text(locale, "Test another answer", "Andere Antwort testen")}</span>
        <textarea rows={4} value={answer} disabled={disabled}
          onChange={(event) => { setAnswer(event.target.value); setResult(null); }} />
      </label>
      <div className="answer-correction__actions">
        <button type="submit" className="ds-btn ds-btn--primary" disabled={disabled || !answer.trim()}>
          {text(locale, "Check answer", "Antwort prüfen")}
        </button>
        <span role="status">
          {result ? <StatusLabel label={checkText(locale, result)} tone={CHECK_TONES[result]} testId="correction-check" /> : null}
        </span>
      </div>
    </form>
  );
}

function ConfirmStep({ outdated, disabled, onConfirm }: { outdated: boolean; disabled: boolean; onConfirm: () => void }) {
  const locale = useLocale();
  return (
    <>
      <p className="answer-correction__note">
        {outdated
          ? text(locale, "This draft belongs to an earlier version of the answer and cannot be confirmed.",
            "Dieser Entwurf gehört zu einer früheren Version der Antwort und kann nicht bestätigt werden.")
          : text(locale, "Only you see this draft. Confirming makes it a regression case for the Workspace.",
            "Nur du siehst diesen Entwurf. Mit der Bestätigung wird er zum Regressionsfall für den Workspace.")}
      </p>
      <div className="answer-correction__actions">
        <button type="button" className="ds-btn ds-btn--primary" disabled={disabled || outdated} onClick={onConfirm}>
          {text(locale, "Confirm for Workspace", "Für Workspace bestätigen")}
        </button>
      </div>
    </>
  );
}

/** One saved correction with its evidence: a draft can be confirmed, a confirmed case can test an answer. */
export function CorrectionDetail({ api, item, answerHash, disabled, onBack, onConfirm, onCheck }: {
  api: CorrectionsApi; item: Correction; answerHash: string; disabled: boolean;
  onBack: () => void; onConfirm: () => void; onCheck: (answer: string) => Promise<CheckState | null>;
}) {
  const locale = useLocale();
  const evidence = useEvidence(api, item.evidence_key);
  const readable = Boolean(evidence.text?.trim());
  return (
    <section className="answer-correction__form">
      <StepHeading>{correctionStateText(locale, item.state)}</StepHeading>
      <dl className="answer-correction__facts">
        <dt>{text(locale, "Passage", "Stelle")}</dt>
        <dd>{readablePassage(item.quote)}</dd>
        <dt>{text(locale, "Correction", "Korrektur")}</dt>
        <dd>{item.correction}</dd>
        <dt>{text(locale, "Problem", "Problem")}</dt>
        <dd>{categoryText(locale, item.category ?? "other")}</dd>
        <dt>{text(locale, "Evidence", "Beleg")}</dt>
        <dd><code>{item.evidence_key}</code></dd>
      </dl>
      <EvidenceSnippet evidence={evidence} source={api.evidenceSource(item.evidence_key)} />
      {item.state === "draft"
        ? <ConfirmStep outdated={item.answer_hash !== answerHash} disabled={disabled || !readable} onConfirm={onConfirm} />
        : <CandidateCheck disabled={disabled} onCheck={onCheck} />}
      <div className="answer-correction__actions">
        <button type="button" className="ds-btn" onClick={onBack}>{text(locale, "Back", "Zurück")}</button>
      </div>
    </section>
  );
}
