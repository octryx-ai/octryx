import { actionBreakdown } from "./policyLifecycleModel";
import type { DraftImpact } from "./policyLifecycleModel";
import { text as t, useLocale } from "../../../i18n/index";
import { formatDateTime } from "../../../features/format/dateTime";

// "Real traffic": what the open draft would have blocked in live traffic, from the draft
// shadow (evaluated next to the published set, never enforced). Per policy: the count, by action, how many users,
// and a few redacted samples. A policy not yet in the draft has nothing to show until it is saved.
export function DraftTraffic({ impact, policyId, inDraft }: { impact: DraftImpact | null; policyId: string; inDraft: boolean }) {
  const locale = useLocale();
  if (!inDraft) {
    return <p className="admin-panel__hint" data-testid="draft-traffic-pending">{t(locale, "Save it into the draft: while a draft exists it runs in shadow next to the published set, and what it would block in live traffic shows here.",
      "Speichern Sie sie im Entwurf: Solange ein Entwurf besteht, wird er neben dem veröffentlichten Satz beobachtet, und hier erscheint, was er im echten Datenverkehr sperren würde.")}</p>;
  }
  if (!impact) return <p className="admin-panel__hint" data-testid="draft-traffic-unavailable">{t(locale, "The draft shadow has no numbers yet.", "Für den beobachteten Entwurf liegen noch keine Zahlen vor.")}</p>;
  const mine = impact.policies[policyId];
  if (!mine) {
    return <p className="admin-panel__hint" data-testid="draft-traffic-none">{t(locale, `In the last ${impact.hours} h no live request would have been blocked by it.`,
      `In den letzten ${impact.hours} Std. hätte sie keine echte Anfrage gesperrt.`)}</p>;
  }
  return (
    <div className="policies__pane" data-testid="draft-traffic">
      <p className="policies__summary">
        {t(locale, `In the last ${impact.hours} h it would have blocked `, `In den letzten ${impact.hours} Std. hätte sie gesperrt: `)}
        <b>{mine.count} {mine.count === 1 ? t(locale, "request", "Anfrage") : t(locale, "requests", "Anfragen")}</b> ({actionBreakdown(mine)})
        {mine.principals ? <>{t(locale, " by ", " von ")}<b>{mine.principals} {mine.principals === 1 ? t(locale, "user", "Person") : t(locale, "users", "Personen")}</b></> : null}.
      </p>
      {mine.samples.length ? (
        <details className="policies__advanced">
          <summary>{t(locale, "Samples", "Beispiele")}</summary>
          <ul className="policies__summary" data-testid="draft-traffic-samples">
            {mine.samples.map((sample, index) => (
              <li key={`${sample.time}-${index}`}>{sample.time ? formatDateTime(sample.time) : ""} · {sample.action} · <span className="admin-policy-inline-code">{sample.resource}</span> · {sample.principal}</li>
            ))}
          </ul>
        </details>
      ) : null}
    </div>
  );
}
