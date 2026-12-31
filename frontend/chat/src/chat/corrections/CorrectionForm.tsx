import { useId } from "react";
import type { FormEvent } from "react";

import { text, useLocale } from "../../i18n/index";
import { readablePassage } from "./answerPassages";
import { EvidenceSnippet, StepHeading } from "./CorrectionParts";
import { categoryText, type CorrectionDraft } from "./correctionModel";
import { CORRECTION_CATEGORIES } from "./correctionsApi";
import type { CorrectionCategory, CorrectionsApi } from "./correctionsApi";
import { useEvidence } from "./useAnswerCorrections";

type Choice<T extends string> = { value: T; label: string; code?: string };

function Choices<T extends string>({ legend, choices, value, disabled, onChoose }: {
  legend: string; choices: Choice<T>[]; value: string; disabled: boolean; onChoose: (value: T) => void;
}) {
  const name = useId();
  return (
    <fieldset className="answer-correction__choices" disabled={disabled}>
      <legend>{legend}</legend>
      <div className="answer-correction__options">
        {choices.map((choice) => (
          <label key={choice.value} className="answer-correction__choice">
            <input type="radio" name={name} value={choice.value} checked={choice.value === value}
              onChange={() => onChoose(choice.value)} />
            <span>{choice.label}{choice.code ? <code>{choice.code}</code> : null}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/** Passage, evidence, correction. Saving needs a snippet the person could actually read. */
export function CorrectionForm({ api, passages, evidenceKeys, draft, setDraft, disabled, onSave }: {
  api: CorrectionsApi; passages: string[]; evidenceKeys: string[];
  draft: CorrectionDraft; setDraft: (draft: CorrectionDraft) => void;
  disabled: boolean; onSave: (draft: CorrectionDraft) => void;
}) {
  const locale = useLocale();
  // A choice made before a reload counts only while the answer still has it.
  const quote = passages.includes(draft.quote) ? draft.quote : "";
  const evidenceKey = evidenceKeys.includes(draft.evidenceKey) ? draft.evidenceKey : "";
  const evidence = useEvidence(api, evidenceKey);
  const correction = draft.correction.trim();
  const ready = Boolean(quote && correction && evidence.text?.trim());
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!ready || disabled) return;
    onSave({ quote, evidenceKey, correction, category: draft.category });
  };

  if (!evidenceKeys.length || !passages.length) {
    return (
      <p className="answer-correction__note" role="status">
        {text(locale, "This answer has no cited workspace source you can open, so it cannot be corrected here.",
          "Diese Antwort zitiert keine Workspace-Quelle, die du öffnen kannst. Sie lässt sich hier nicht korrigieren.")}
      </p>
    );
  }
  return (
    <form className="answer-correction__form" onSubmit={submit}>
      <StepHeading>{text(locale, "New correction", "Neue Korrektur")}</StepHeading>
      <Choices legend={text(locale, "1. Which passage is wrong?", "1. Welche Stelle ist falsch?")}
        choices={passages.map((passage) => ({ value: passage, label: readablePassage(passage) }))}
        value={quote} disabled={disabled} onChoose={(value) => setDraft({ ...draft, quote: value })} />
      <Choices legend={text(locale, "2. Which source shows it?", "2. Welche Quelle belegt das?")}
        choices={evidenceKeys.map((key, index) => ({
          value: key, label: text(locale, `Source ${index + 1}`, `Quelle ${index + 1}`), code: key,
        }))}
        value={evidenceKey} disabled={disabled} onChoose={(value) => setDraft({ ...draft, evidenceKey: value })} />
      <EvidenceSnippet evidence={evidence} source={api.evidenceSource(evidenceKey)} />
      <label className="admin-panel__field">
        <span>{text(locale, "3. What is correct?", "3. Was ist richtig?")}</span>
        <textarea rows={3} value={draft.correction} disabled={disabled}
          onChange={(event) => setDraft({ ...draft, correction: event.target.value })} />
      </label>
      <Choices legend={text(locale, "4. What kind of problem is it?", "4. Was für ein Problem ist es?")}
        choices={CORRECTION_CATEGORIES.map((category) => ({ value: category, label: categoryText(locale, category) }))}
        value={draft.category} disabled={disabled} onChoose={(category) => setDraft({ ...draft, category })} />
      <div className="answer-correction__actions">
        <button type="submit" className="ds-btn ds-btn--primary" disabled={disabled || !ready}>
          {text(locale, "Save private draft", "Privaten Entwurf speichern")}
        </button>
      </div>
    </form>
  );
}
