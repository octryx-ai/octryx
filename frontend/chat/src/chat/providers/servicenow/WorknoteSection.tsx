import { text, type Locale } from "../../../i18n/index";
import { PlainText } from "../../work/WorkSourceParts";
import type { WorkItem } from "../../work/workItemTypes";
import type { Worknote } from "../workTypes";

// "Send as work note": disabled with its reason, or the exact text to confirm before it is sent.
export function WorknoteSection({ item, worknote, busy, hasAnalysis, confirming, setConfirming, onSend, locale }: {
  item: WorkItem; worknote: Worknote | null; busy: boolean; hasAnalysis: boolean; confirming: boolean;
  setConfirming: (value: boolean) => void; onSend: () => void; locale: Locale;
}) {
  const say = (english: string, german: string) => text(locale, english, german);
  const disabledWhy = worknote && !worknote.available ? worknote.reason(locale)
    : !worknote && !hasAnalysis ? say("there is no analysis to send yet", "es gibt noch keine Analyse zum Senden") : null;
  const target = worknote?.available && worknote.number ? worknote.number : item.source_key;
  return (
    <div className="work-analysis__worknote">
      <button type="button" className="work-area__button" data-testid="worknote-send"
        disabled={busy || !worknote?.available} onClick={() => setConfirming(true)}>
        {say("Send as work note", "Als Work Note senden")}
      </button>
      {disabledWhy ? (
        <span className="work-detail__empty" data-testid="worknote-disabled">{say("Disabled", "Nicht verfügbar")}: {disabledWhy}.</span>
      ) : null}
      {confirming && worknote?.available ? (
        <div className="work-transition__block" role="group" aria-label={say("Confirm the work note", "Work Note bestätigen")} data-testid="worknote-confirm">
          <p className="work-transition__heading">
            {say(`Send this summary to ${target} as a work note?`, `Diese Zusammenfassung als Work Note an ${target} senden?`)}
          </p>
          <PlainText text={worknote.text} empty="" testId="worknote-text" />
          <p className="work-detail__empty">
            {say("Only the summary is sent; the evidence stays in Octryx.", "Nur die Zusammenfassung wird gesendet; die Belege bleiben in Octryx.")}
          </p>
          <div className="work-analysis__actions">
            <button type="button" className="work-area__button is-active" disabled={busy} onClick={onSend}>
              {busy ? say("Sending…", "Wird gesendet…") : say("Send work note", "Work Note senden")}
            </button>
            <button type="button" className="work-area__button" disabled={busy} onClick={() => setConfirming(false)}>{say("Cancel", "Abbrechen")}</button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
