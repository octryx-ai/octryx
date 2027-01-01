import { text, useLocale } from "../../../../i18n/index";
import type { Locale } from "../../../../i18n/index";

/** What an action did, worded when it is shown, so an open notice follows a change of language. */
export type SourcesNoticeState = { words: (locale: Locale) => string; done?: boolean };

// The one line above the sources about the last action; "done" marks a confirmed change (paused, removed).
export function SourcesNotice({ notice, onDismiss }: { notice: SourcesNoticeState; onDismiss: () => void }) {
  const locale = useLocale();
  return (
    <div className={`${notice.done ? "admin-panel__success " : ""}confirm-action__notice knowledge-sources__message`} role="status"
      data-testid={notice.done ? "action-done" : "sources-message"}>
      <span>{notice.words(locale)}</span>
      <button type="button" className="admin-panel__action-btn knowledge-source__action" onClick={onDismiss}>
        {text(locale, "Dismiss", "Schließen")}
      </button>
    </div>
  );
}
