import { text, useLocale } from "../../../i18n/index";
import { approvalModeBadgeText, type ApprovalRule } from "./approvalRule";

// The current approval rule as a small badge (Policies status strip, skill catalog header).
export function ApprovalRuleBadge({ rule }: { rule: ApprovalRule }) {
  const locale = useLocale();
  return (
    <span
      className={`work-badge ${rule.selfApprovalAllowed ? "work-badge--attention" : "work-badge--neutral"}`}
      title={rule.selfApprovalAllowed
        ? text(locale, "An admin may approve and publish their own changes (Settings → Governance → Approval rule).",
          "Ein Admin darf eigene Änderungen freigeben und veröffentlichen (Einstellungen → Governance → Freigaberegel).")
        : text(locale, "A second admin approves every governed change (Settings → Governance → Approval rule).",
          "Ein zweiter Admin gibt jede verwaltete Änderung frei (Einstellungen → Governance → Freigaberegel).")}
      data-testid="approval-rule-badge"
    >
      {approvalModeBadgeText(rule, locale)}
    </span>
  );
}
