import { PolicySentence } from "../../features/policyEngine/PolicySentence";
import { writePolicyFilter } from "../../features/policyEngine/policyLinks";
import { text, useLocale } from "../../i18n/index";
import { policyText } from "./workspacePolicyGerman";
import type { PlatformPolicyLine } from "./workspacePolicyModel";
import "../../features/policyEngine/policiesPage.css";

type PolicyTab = "cedarPolicies" | "policyTestBench";

// Agents → Governance → Policy, "Platform policies for this Workspace": the published custom
// policies that can block agents here, as sentences. Platform admins get "Open in Policies" (the list filtered by
// this Workspace) and "Test a request" (the test bench).
export function WorkspacePlatformPolicies({ workspaceId, policies, onOpenAdminTab }: {
  workspaceId: string;
  policies: PlatformPolicyLine[] | null;
  onOpenAdminTab?: (tab: PolicyTab) => void;
}) {
  const locale = useLocale();
  if (policies === null) return null;
  return (
    <section className="admin-panel__card workspace-classification" aria-label={policyText(locale, "Platform policies")} data-testid="workspace-platform-policies">
      <div className="admin-panel__section-header">
        <span>{policyText(locale, "Platform policies for this Workspace")}</span>
        <span className="work-badge work-badge--neutral" data-testid="workspace-platform-policies-count">
          {text(locale, `${policies.length} apply`, `${policies.length} gültig`)}
        </span>
      </div>
      <p className="admin-panel__hint">{policyText(locale, "Custom policies published by platform admins that can block agents in this Workspace.")}</p>
      {policies.length ? policies.map((item) => (
        <div key={item.id} className="policies__summary" data-testid="workspace-platform-policy">
          ● <PolicySentence segments={item.sentence} className="policies__summary" />
          {item.source === "hand_written" ? <> <span className="work-badge work-badge--neutral">{policyText(locale, "Hand-written")}</span></> : null}
        </div>
      )) : <p className="admin-panel__hint" data-testid="workspace-platform-policies-none">{policyText(locale, "No platform policy blocks anything here.")}</p>}
      {onOpenAdminTab ? (
        <div className="policies__row">
          <button type="button" className="admin-panel__action-btn" data-testid="workspace-platform-policies-open"
            onClick={() => { writePolicyFilter({ workspace: workspaceId }); onOpenAdminTab("cedarPolicies"); }}>{policyText(locale, "Open in Policies →")}</button>
          <button type="button" className="admin-panel__action-btn" data-testid="workspace-platform-policies-test"
            onClick={() => onOpenAdminTab("policyTestBench")}>{policyText(locale, "Test a request")}</button>
        </div>
      ) : null}
    </section>
  );
}
