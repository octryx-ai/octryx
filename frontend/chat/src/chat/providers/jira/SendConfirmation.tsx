import { text, useLocale } from "../../../i18n/index";

export function SendConfirmation({ count, busy, onSend, onCancel }: {
  count: number; busy: boolean; onSend: () => void; onCancel: () => void;
}) {
  const locale = useLocale();
  const say = (english: string, german: string) => text(locale, english, german);
  return (
    <div className="work-analysis__confirm" role="group" aria-label={say("Confirm the questions", "Fragen bestätigen")} data-testid="analysis-questions-confirm">
      <p className="work-analysis__confirm-text">
        {say(`Post ${count === 1 ? "this question" : `these ${count} questions`} as one Jira comment that mentions the reporter?`,
          `${count === 1 ? "Diese Frage" : `Diese ${count} Fragen`} als einen Jira-Kommentar veröffentlichen, der die meldende Person erwähnt?`)}
      </p>
      <div className="work-analysis__actions">
        <button type="button" className="work-area__button is-active" disabled={busy} onClick={onSend}>
          {busy ? say("Sending…", "Wird gesendet…") : say("Send questions", "Fragen senden")}
        </button>
        <button type="button" className="work-area__button" disabled={busy} onClick={onCancel}>{say("Cancel", "Abbrechen")}</button>
      </div>
    </div>
  );
}
