import { issueName } from "../../providers/workSources";
// The selected Change Plan: status row, version delta, its plan blocks, open questions and the reviewer decision.

import { text, useLocale, type Locale } from "../../i18n/index";
import { StatusLabel } from "../../layout/StatusLabel";
import { isIssueSource } from "./incident/workSourceModel";
import type { WorkItem } from "./workItemTypes";
import type { WorkChangePlan } from "./workChangePlanTypes";
import { WorkPlanClarificationAnswers, type ClarificationAnswerResult } from "./WorkPlanClarificationAnswers";
import type { ClarificationAnswer } from "./workPlanClarificationModel";
import { CompactObjects, PlanBlock, StringList, VersionDelta } from "./WorkChangePlanBlocks";
import { planAuthorLabel, planTypeLabel, planUsageLabel } from "./workChangePlanLabels";
import { planStatusTone, planStatusWord } from "./workPlansText";

type PlanDecision = "approve" | "reject" | "request_clarification";
type SourceType = WorkItem["source_type"];

export function WorkChangePlanView({ sourceType, selected, newest, previous, busyAction, canDecide, decisionText, setDecisionText,
  answerPlan, decide }: {
  sourceType: SourceType;
  selected: WorkChangePlan;
  newest: WorkChangePlan | null;
  previous: WorkChangePlan | null;
  busyAction: string | null;
  canDecide: boolean;
  decisionText: string;
  setDecisionText: (text: string) => void;
  answerPlan: (
    plan: WorkChangePlan,
    payload: { expected_latest_version: number; answers: ClarificationAnswer[] },
  ) => Promise<ClarificationAnswerResult>;
  decide: (action: PlanDecision) => Promise<void>;
}) {
  const locale = useLocale();
  return (
    <>
      <div className="work-change-plan__status-row">
        <StatusLabel label={planStatusWord(locale, selected.status)} tone={planStatusTone(selected.status)} />
        <span>{planTypeLabel(selected, locale)}</span>
        <span>{planAuthorLabel(selected, locale)}</span>
        <span>{planUsageLabel(selected, locale)}</span>
        <span>
          {isIssueSource({ source_type: sourceType }) ? text(locale, `${issueName} sync`, `${issueName}-Abgleich`)
            : text(locale, "Source sync", "Quellabgleich")}:{" "}
          {selected.source_sync_preview?.will_mutate_source
            ? text(locale, "will sync", "wird abgeglichen") : text(locale, "preview only", "nur Vorschau")}
        </span>
        {selected.supersedes_plan_id
          ? <span>{text(locale, "Supersedes previous plan", "Ersetzt den vorherigen Plan")}</span> : null}
      </div>

      <p className="work-change-plan__basis" data-testid="change-plan-basis">
        {text(locale,
          "Planned, not observed: this version says what is intended. What was really done is recorded in the work item's runs and pull requests.",
          "Geplant, nicht beobachtet: Diese Version sagt, was vorgesehen ist. Was wirklich getan wurde, steht in den Läufen und Pull Requests des Vorgangs.")}
      </p>

      {previous ? <VersionDelta current={selected} previous={previous} /> : null}

      <PlanBlock title={text(locale, "Understood request", "Verstandene Anfrage")}>
        <p>{selected.understood_request}</p>
      </PlanBlock>

      <PlanBlock title={text(locale, "Open questions", "Offene Fragen")}>
        <WorkPlanClarificationAnswers plan={selected} newest={newest} busy={Boolean(busyAction)} onAnswer={answerPlan} />
      </PlanBlock>

      <PlanContents selected={selected} />
      <ApprovalComment body={selected.source_sync_preview?.comment_body} sourceType={sourceType} />

      {canDecide ? (
        <PlanDecisionForm selected={selected} busy={Boolean(busyAction)} decisionText={decisionText}
          setDecisionText={setDecisionText} decide={decide} />
      ) : null}
    </>
  );
}

function PlanDecisionForm({ selected, busy, decisionText, setDecisionText, decide }: {
  selected: WorkChangePlan;
  busy: boolean;
  decisionText: string;
  setDecisionText: (text: string) => void;
  decide: (action: PlanDecision) => Promise<void>;
}) {
  const locale = useLocale();
  return (
    <div className="work-change-plan__decision">
      <textarea
        value={decisionText}
        disabled={busy}
        onChange={(event) => setDecisionText(event.target.value)}
        aria-label={text(locale, `Decision note for version ${selected.version}`, `Notiz zur Entscheidung über Version ${selected.version}`)}
        placeholder={text(locale,
          `Decision note for version ${selected.version}, rejection reason, or clarification request...`,
          `Notiz zu Version ${selected.version}, Ablehnungsgrund oder Rückfrage...`)}
      />
      <div>
        <DecisionButton primary busy={busy} onClick={() => void decide("approve")}
          label={text(locale, `Approve v${selected.version}`, `v${selected.version} freigeben`)} />
        <DecisionButton busy={busy} onClick={() => void decide("request_clarification")}
          label={text(locale, "Clarify", "Rückfrage stellen")} />
        <DecisionButton busy={busy} onClick={() => void decide("reject")}
          label={text(locale, "Reject", "Ablehnen")} />
      </div>
    </div>
  );
}

function DecisionButton({ label, primary = false, busy, onClick }: { label: string; primary?: boolean; busy: boolean; onClick: () => void }) {
  return (
    <button type="button" className={`work-area__button${primary ? " is-active" : ""}`} disabled={busy} onClick={onClick}>
      {label}
    </button>
  );
}

function planEntryKinds(locale: Locale) {
  return {
    repository: text(locale, "repository", "Repository"),
    branch: text(locale, "branch", "Branch"),
    validation: text(locale, "validation", "Validierung"),
    risk: text(locale, "risk", "Risiko"),
    approval: text(locale, "approval", "Freigabe"),
    reviewer: text(locale, "recommended reviewer", "empfohlener Prüfer"),
  };
}

// What the version plans, block by block; recorded values are shown as they are.
function PlanContents({ selected }: { selected: WorkChangePlan }) {
  const locale = useLocale();
  const kind = planEntryKinds(locale);
  return (
    <>
      <PlanBlock title={text(locale, "Assumptions", "Annahmen")}>
        <StringList values={selected.assumptions} emptyText={text(locale, "No assumptions captured.", "Keine Annahmen erfasst.")} />
      </PlanBlock>

      <PlanBlock title={text(locale, "Repository and branch plan", "Geplante Repositorys und Branches")}>
        <CompactObjects
          values={[
            ...selected.affected_repositories.map((entry) => ({ kind: kind.repository, ...entry })),
            ...selected.proposed_branches.map((entry) => ({ kind: kind.branch, ...entry })),
          ]}
          emptyText={text(locale, "No repository impact captured.", "Keine betroffenen Repositorys erfasst.")}
        />
      </PlanBlock>

      <PlanBlock title={text(locale, "Validation and risks", "Validierung und Risiken")}>
        <CompactObjects
          values={[
            ...selected.validation_plan.map((entry) => ({ kind: kind.validation, ...entry })),
            ...selected.security_risks.map((entry) => ({ kind: kind.risk, ...entry })),
          ]}
          emptyText={text(locale, "No validation or risk items captured.", "Keine Validierungen oder Risiken erfasst.")}
        />
      </PlanBlock>

      <PlanBlock title={text(locale, "Review and approval contract", "Vereinbarte Prüfung und Freigabe")}>
        <CompactObjects
          values={[
            ...selected.required_approvals.map((entry) => ({ kind: kind.approval, ...entry })),
            ...selected.reviewer_recommendations.slice(0, 3).map((entry) => ({
              kind: kind.reviewer,
              display_name: entry.display_name,
              score: entry.score,
              available: entry.available,
            })),
          ]}
          emptyText={text(locale, "No reviewer or approval data captured.", "Keine Angaben zu Prüfern oder Freigaben erfasst.")}
        />
      </PlanBlock>

      <PlanBlock title="Rollback">
        <p>{selected.rollback_plan || text(locale, "No rollback considerations captured.", "Keine Überlegungen zum Rollback erfasst.")}</p>
      </PlanBlock>
    </>
  );
}

function ApprovalComment({ body, sourceType }: { body?: string | null; sourceType: SourceType }) {
  const locale = useLocale();
  if (!body) return null;
  return isIssueSource({ source_type: sourceType }) ? (
    <PlanBlock title={text(locale, `${issueName} approval comment`, `${issueName}-Kommentar zur Freigabe`)}>
      <pre>{body}</pre>
    </PlanBlock>
  ) : (
    <PlanBlock title={text(locale, "Approval comment for the source", "Kommentar zur Freigabe für die Quelle")}>
      <pre>{body}</pre>
    </PlanBlock>
  );
}
