import { useLocale } from "../../i18n/index";
import { exceptionText, statusBadgeText } from "./workBadgeText";
import type { WorkException } from "./workItemExceptions";
import { badgeTone } from "./workUtils";

/** The exception badges of an item (workItemExceptions); nothing when the item is ordinary. */
export function ExceptionBadges({ exceptions }: { exceptions: WorkException[] }) {
  const locale = useLocale();
  if (!exceptions.length) return null;
  return (
    <>
      {exceptions.map((exception) => (
        <span key={exception.key} className={`work-badge work-badge--${exception.tone}`} data-testid="work-exception">
          {exceptionText(locale, exception)}
        </span>
      ))}
    </>
  );
}

export function Badge({ value, labelPrefix }: { value: string; labelPrefix?: string }) {
  const locale = useLocale();
  return (
    <span className={`work-badge work-badge--${badgeTone(value)}`}>
      {labelPrefix ? `${labelPrefix}: ` : ""}
      {statusBadgeText(locale, value)}
    </span>
  );
}
