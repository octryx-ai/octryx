import type { CodingApprovalEvidence, CodingSessionSummary, CodingValidationEvidence } from "./codingTypes";
import { latestByVersion } from "./codingSessionValues";
import { useLocale } from "../../i18n/index";
import { detailText } from "./codingDetailGerman";
import { approvalText, statusText, validationText } from "./codingDetailText";
import { plannedCheckCount } from "./codingEvidenceModel";
import { EvidenceList, KeyValue } from "./codingDetailParts";

// The Plan step's evidence: the latest plan's facts, planned and recorded side by side.
export function CodingPlanEvidence({
  latestPlan,
  session,
  validation,
  approvals,
}: {
  latestPlan: ReturnType<typeof latestByVersion>;
  session: CodingSessionSummary;
  validation: CodingValidationEvidence;
  approvals: CodingApprovalEvidence;
}) {
  const locale = useLocale();
  if (!latestPlan) {
    return (
      <div className="work-empty">
        <div className="work-empty__eyebrow">{detailText(locale, "No plan")}</div>
        <h2>{detailText(locale, "No Change Plan is attached to this Coding Session.")}</h2>
        <p>{detailText(locale, "Open the Work Item to generate or approve a governed Change Plan first.")}</p>
      </div>
    );
  }
  return (
    <div className="coding-detail__stack">
      <div className="coding-detail__grid">
        <KeyValue label="Plan" value={`${latestPlan.title} (v${latestPlan.version})`} />
        <KeyValue label="Status" value={statusText(locale, latestPlan.status)} />
        <KeyValue label="Repositories" value={session.repositories.join(", ") || detailText(locale, "Not planned")} />
        <KeyValue label="Planned checks" value={String(plannedCheckCount(latestPlan))} />
        <KeyValue label="Recorded validation" value={validationText(locale, validation)} />
        <KeyValue label="Approvals" value={approvalText(locale, approvals)} />
      </div>
      <PlannedWork plan={latestPlan} />
      <PlanRisks plan={latestPlan} />
    </div>
  );
}

type Plan = NonNullable<ReturnType<typeof latestByVersion>>;

// What the plan understood and will change.
function PlannedWork({ plan }: { plan: Plan }) {
  return (
    <>
      <EvidenceList title="Understood request" values={[plan.understood_request]} />
      <EvidenceList
        title="Repository scope"
        values={plan.affected_repositories}
        emptyText="No repository scope captured."
      />
      <EvidenceList
        title="Proposed branches"
        values={plan.proposed_branches}
        emptyText="No branch plan captured."
      />
      <EvidenceList
        title="Planned files"
        values={plan.planned_files}
        emptyText="No planned files captured."
      />
      <EvidenceList
        title="Validation plan"
        values={plan.validation_plan}
        emptyText="No validation commands captured."
      />
    </>
  );
}

// What the plan leaves open, risks and needs before it runs.
function PlanRisks({ plan }: { plan: Plan }) {
  const locale = useLocale();
  return (
    <>
      <EvidenceList title="Assumptions" values={plan.assumptions} />
      <EvidenceList title="Open questions" values={plan.open_questions} emptyText="No open questions." />
      <EvidenceList title="Security risks" values={plan.security_risks} emptyText="No security risks captured." />
      <EvidenceList
        title="Required approvals"
        values={plan.required_approvals}
        emptyText="This plan lists no required approvals."
      />
      <EvidenceList title="Rollback" values={[plan.rollback_plan || detailText(locale, "Not captured")]} />
    </>
  );
}
