import { formatLocaleDate, useLocale } from "../../../../i18n/index";
import { StatusLabel } from "../../../../layout/StatusLabel";
import type { StatusTone } from "../../../../layout/StatusLabel";
import type { VerificationItem, VerificationReason } from "./verificationApi";
import { verificationCopy } from "./verificationCopy";

const TONES: Record<VerificationReason, StatusTone> = { changed: "attention", expired: "attention", current: "neutral", retired: "neutral" };

export function VerificationStatus({ reason }: { reason: VerificationReason }) {
  const copy = verificationCopy(useLocale());
  return <StatusLabel label={copy.reason(reason)} tone={TONES[reason] ?? "neutral"} />;
}

/** The validity is a calendar day, so it is shown as that day in every time zone. */
export function VerificationDay({ value }: { value: string | null }) {
  const locale = useLocale();
  return <>{formatLocaleDate(locale, value, "UTC", verificationCopy(locale).noDate)}</>;
}

export function VerificationFacts({ item }: { item: VerificationItem }) {
  const copy = verificationCopy(useLocale());
  return (
    <dl className="knowledge-verification__facts">
      <div><dt>{copy.status}</dt><dd><VerificationStatus reason={item.reason} /></dd></div>
      <div><dt>{copy.reviewer}</dt><dd>{item.reviewer ?? copy.noReviewer}</dd></div>
      <div><dt>{copy.validUntil}</dt><dd><VerificationDay value={item.valid_until} /></dd></div>
      <div className="knowledge-verification__wide"><dt>{copy.statement}</dt><dd className="knowledge-page__quote">{item.quote}</dd></div>
      <div className="knowledge-verification__wide"><dt>{copy.correction}</dt><dd className="knowledge-page__quote">{item.correction}</dd></div>
    </dl>
  );
}
