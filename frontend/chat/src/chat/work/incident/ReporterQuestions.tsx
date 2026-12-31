import { useState } from "react";

import { text, useLocale, type Locale } from "../../../i18n/index";
import {
  canSendQuestions,
  readAskReporterAnswer,
  type ReporterQuestion,
} from "../../../features/securityControls/securityControlsModel";
import { providerWork } from "../../providers/installedWork";
import { askRefusal, attemptText, questionState } from "./reporterQuestionText";

// The analysis's open questions for the reporter. An automatic analysis only proposes them: a person reads them
// and sends them with an in-place confirmation, which posts one source comment that mentions the reporter. The state
// line says what happened (proposed, sent, or why not, in words). Everyone who can read the analysis may send (the
// route has the same check); a refusal is shown in place. A send that did not reach source keeps the questions
// proposed and the button active, and says why. `installed`: the connector that posts the comment is installed; without
// it the questions and what happened to them stay readable, and nothing can be sent.
export function ReporterQuestions({ workItemId, analysisId, questions, initial, installed }: {
  workItemId: string; analysisId: string | null; questions: string[]; initial: ReporterQuestion | null; installed: boolean;
}) {
  const locale = useLocale();
  const say = (english: string, german: string) => text(locale, english, german);
  const [question, setQuestion] = useState(initial);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<{ say: (locale: Locale) => string | null } | null>(null);
  if (!questions.length) return null;
  const reporter = providerWork.find((pack) => pack.reporter)?.reporter;
  const SendConfirmation = reporter?.Confirmation;
  const sendable = reporter && installed && Boolean(analysisId) && canSendQuestions(question, questions.length);
  const state = questionState(locale, question);
  const error = failure?.say(locale);

  const send = async () => {
    if (!reporter || !installed || !analysisId) return;
    setBusy(true);
    setFailure(null);
    try {
      const answer = await reporter.ask(workItemId, analysisId);
      setQuestion(readAskReporterAnswer(answer).question ?? question);
      setFailure({ say: (current) => attemptText(current, answer) });
      setConfirming(false);
    } catch (refused) {
      setFailure({ say: (current) => askRefusal(current, refused) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="work-analysis__questions" data-testid="analysis-questions">
      <h4 className="work-analysis__heading">{say("Open questions for the reporter", "Offene Fragen an die meldende Person")}</h4>
      <ul className="work-detail__object-list">{questions.map((value) => <li key={value}>{value}</li>)}</ul>
      {state ? <p className="work-detail__empty" data-testid="analysis-questions-state" role="status">{state}</p> : null}
      {sendable && !confirming ? (
        <div className="work-analysis__actions">
          <button type="button" className="work-area__button" data-testid="analysis-questions-send"
            onClick={() => { setFailure(null); setConfirming(true); }}>
            {say("Send questions to reporter", "Fragen an die meldende Person senden")}
          </button>
        </div>
      ) : null}
      {SendConfirmation && sendable && confirming ? (
        <SendConfirmation count={questions.length} busy={busy} onSend={() => void send()} onCancel={() => setConfirming(false)} />
      ) : null}
      {error ? <p className="work-area__error" role="alert" data-testid="analysis-questions-error">{error}</p> : null}
    </div>
  );
}
