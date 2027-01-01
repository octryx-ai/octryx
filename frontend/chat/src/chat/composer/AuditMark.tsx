// The quiet audit mark: a small lock instead of "POLICIES ENFORCED · ALL RUNS AUDITED" in capitals; the
// sentence is the tooltip. It sits in the chat header's context line, next to the runtime.
import { text, useLocale } from "../../i18n/index";

export const AUDIT_MARK_TITLE = "Policies are enforced and every run is audited.";

export function AuditMark() {
  const locale = useLocale();
  return (
    <span className="composer__audit-mark" data-testid="chat-audit-mark"
      title={text(locale, AUDIT_MARK_TITLE, "Richtlinien werden durchgesetzt und jeder Lauf wird protokolliert.")}>
      <svg viewBox="0 0 20 20" aria-hidden="true">
        <rect x="4.5" y="9" width="11" height="8" rx="1.6" />
        <path d="M7 9V6.5a3 3 0 0 1 6 0V9" />
      </svg>
      <span>{text(locale, "Audited", "Protokolliert")}</span>
    </span>
  );
}
