import { useEffect, useMemo, useState } from "react";

import { loadWorkspacePolicySummary } from "../../features/dataClassification/dataClassificationApi";
import { text, useLocale } from "../../i18n/index";
import { policyText } from "./workspacePolicyGerman";
import { policyLoadErrorText, readWorkspacePolicy, seatText, sourceWords } from "./workspacePolicyModel";
import type { ToolRuleLine, WorkspacePolicy } from "./workspacePolicyModel";
import { WorkspacePlatformPolicies } from "./WorkspacePlatformPolicies";
import "../../features/dataClassification/dataClassification.css";

type OpenAdminTab = (tab: "classificationPolicy" | "runtimeLimits" | "cedarPolicies" | "policyTestBench") => void;

const Unstated = ({ what }: { what: string }) =>
  <p className="admin-panel__hint">{policyText(useLocale(), `The server did not state ${what}.`)}</p>;

function RuleList({ lines, testId }: { lines: ToolRuleLine[]; testId: string }) {
  return (
    <ul className="workspace-classification__lines" data-testid={testId}>
      {lines.map((line) => <li key={line.id}><code>{line.subject}</code> {line.text}</li>)}
    </ul>
  );
}

// The answer is kept as sent and read in the shown language, so a language switch needs no new request.
function useWorkspacePolicy(projectId: string) {
  const locale = useLocale();
  const [answer, setAnswer] = useState<{ payload: unknown } | { error: unknown } | null>(null);

  useEffect(() => {
    let current = true;
    setAnswer(null);
    loadWorkspacePolicySummary(projectId)
      .then((payload: unknown) => { if (current) setAnswer({ payload }); })
      .catch((error: unknown) => { if (current) setAnswer({ error }); });
    return () => { current = false; };
  }, [projectId]);

  return useMemo((): { policy: WorkspacePolicy | null; problem: string | null } => {
    if (!answer) return { policy: null, problem: null };
    if ("error" in answer) return { policy: null, problem: policyLoadErrorText(answer.error, locale) };
    const policy = readWorkspacePolicy(answer.payload, locale);
    return { policy, problem: policy ? null : policyText(locale, "The server's answer was not a Workspace policy.") };
  }, [answer, locale]);
}

function ClassificationRules({ policy }: { policy: WorkspacePolicy }) {
  const locale = useLocale();
  if (!policy.classification) {
    return (
      <p className="security-field-hint--attention" data-testid="workspace-policy-unclassified">
        {policyText(locale, "No classification is set, so no level's rules apply: seat sessions are refused and Knowledge runs without the reranker and remote embeddings.")}
      </p>
    );
  }
  if (!policy.rules.length) return <Unstated what="the rules of this level" />;
  return (
    <ul className="workspace-classification__lines" data-testid="workspace-policy-rules">
      {policy.rules.map((line) => (
        <li key={line.key} data-allowed={line.allowed === null ? undefined : line.allowed ? "yes" : "no"}>
          {line.allowed === null ? <span className="workspace-classification__mark workspace-classification__mark--pending" aria-hidden="true">·</span>
            : <span className={`workspace-classification__mark workspace-classification__mark--${line.allowed ? "yes" : "no"}`} aria-hidden="true">{line.allowed ? "✓" : "✗"}</span>}
          {line.label}: {line.value}
        </li>
      ))}
    </ul>
  );
}

function ClassificationSection({ policy, adminLink }: { policy: WorkspacePolicy; adminLink?: OpenAdminTab }) {
  const locale = useLocale();
  const source = sourceWords(policy.classificationSource, locale);
  const label = policyText(locale, "Classification");
  return (
    <section className="admin-panel__card workspace-classification" aria-label={label} data-testid="workspace-policy-classification">
      <div className="admin-panel__section-header">
        <div className="workspace-policy__classification">
          <span>{label}: {policy.classification ?? policyText(locale, "not set")}</span>
          {source ? <p className="admin-panel__hint">{text(locale, "Source", "Quelle")}: {source}</p> : null}
        </div>
        {adminLink ? (
          <button type="button" className="admin-panel__action-btn" data-testid="workspace-policy-open-matrix" onClick={() => adminLink("classificationPolicy")}>
            {policyText(locale, "Open the classification policy")}
          </button>
        ) : null}
      </div>
      {policy.matrixInvalid ? (
        <p className="workspace-classification__message" role="alert" data-testid="workspace-policy-matrix-invalid">
          {policyText(locale, "The classification policy could not be read: every level is locked down until a platform admin fixes it.")}
        </p>
      ) : null}
      <ClassificationRules policy={policy} />
      <p className="admin-panel__hint" data-testid="workspace-policy-seat">{seatText(policy.seat, locale)}</p>
    </section>
  );
}

function BudgetList({ budgets }: { budgets: WorkspacePolicy["budgets"] }) {
  const locale = useLocale();
  if (budgets === null) return <Unstated what="the budgets" />;
  if (!budgets.length) return <p className="admin-panel__hint">{policyText(locale, "No budget is set.")}</p>;
  return (
    <ul className="workspace-classification__lines" data-testid="workspace-policy-budgets">
      {budgets.map((line) => <li key={line.key}>{line.label}: {line.value}{line.source ? ` (${line.source})` : ""}</li>)}
    </ul>
  );
}

function ModelsAndBudgetsSection({ policy, adminLink }: { policy: WorkspacePolicy; adminLink?: OpenAdminTab }) {
  const locale = useLocale();
  return (
    <section className="admin-panel__card workspace-classification" aria-label={policyText(locale, "Models and budgets")}>
      <span className="workspace-classification__heading">{policyText(locale, "Allowed company models")}</span>
      {policy.models === null ? <Unstated what="the allowed models" />
        : <p className="admin-panel__hint" data-testid="workspace-policy-models">
          {policy.models.length ? policy.models.join(", ") : policyText(locale, "No company model is allowed here.")}
        </p>}
      {policy.deniedModels.length ? (
        <ul className="workspace-classification__lines" data-testid="workspace-policy-denied-models">
          {policy.deniedModels.map((entry) => (
            <li key={entry.alias}>
              <span className="workspace-classification__mark workspace-classification__mark--no" aria-hidden="true">✗</span>
              {entry.alias} {text(locale, "not allowed here", "hier nicht erlaubt")}{entry.reason ? ` (${entry.reason})` : ""}
            </li>
          ))}
        </ul>
      ) : null}
      <div className="admin-panel__section-header">
        <span className="workspace-classification__heading">{policyText(locale, "Budgets")}</span>
        {adminLink ? (
          <button type="button" className="admin-panel__action-btn" data-testid="workspace-policy-open-limits" onClick={() => adminLink("runtimeLimits")}>
            {policyText(locale, "Limits & budgets")}
          </button>
        ) : null}
      </div>
      <BudgetList budgets={policy.budgets} />
    </section>
  );
}

function ToolRulesSection({ policy }: { policy: WorkspacePolicy }) {
  const locale = useLocale();
  const reason = policy.gateway?.reason ?? "policy_invalid";
  return (
    <section className="admin-panel__card workspace-classification" aria-label={policyText(locale, "Tool rules")}>
      <span className="workspace-classification__heading">{policyText(locale, "Tool rules for agent clients")}</span>
      {policy.gateway && !policy.gateway.ok ? (
        <p className="workspace-classification__message" role="alert" data-testid="workspace-policy-gateway-invalid">
          {text(locale, `The agent gateway policy of this Workspace needs configuration (${reason}), so no tool rule can be shown.`,
            `Die Agenten-Gateway-Richtlinie dieses Workspace muss konfiguriert werden (${reason}); daher kann keine Werkzeugregel angezeigt werden.`)}
        </p>
      ) : policy.gateway?.source ? (
        <p className="admin-panel__hint" data-testid="workspace-policy-gateway-source">
          {text(locale, "Source", "Quelle")}: {sourceWords(policy.gateway.source, locale)}
        </p>
      ) : null}
      {policy.toolRules === null ? <Unstated what="the tool rules" />
        : policy.toolRules.length ? <RuleList lines={policy.toolRules} testId="workspace-policy-tool-rules" />
          : <p className="admin-panel__hint">{policyText(locale, "No tool rule is set.")}</p>}
      {policy.clientPermissions.length ? <RuleList lines={policy.clientPermissions} testId="workspace-policy-permissions" /> : null}
    </section>
  );
}

function ConnectorsSection({ connectors }: { connectors: WorkspacePolicy["connectors"] }) {
  const label = policyText(useLocale(), "Connectors");
  return (
    <section className="admin-panel__card workspace-classification" aria-label={label}>
      <span className="workspace-classification__heading">{label}</span>
      {connectors === null ? <Unstated what="the connectors" /> : (
        <ul className="workspace-classification__lines" data-testid="workspace-policy-connectors">
          {connectors.map((line) => <li key={line.family}>{line.label}: {line.mode}</li>)}
        </ul>
      )}
    </section>
  );
}

// Agents → Governance → "Policy": everything that governs agents in this Workspace on one read-only page —
// the classification and its rules, seat, models, budgets, the agent gateway's tool rules and the connectors.
// Platform admins (the server's `can_edit`) get links to the classification policy matrix, to Limits & budgets and
// to the platform policies that apply here.
export function AgentsWorkspacePolicy({ projectId, onOpenAdminTab }: {
  projectId: string;
  onOpenAdminTab?: OpenAdminTab;
}) {
  const locale = useLocale();
  const { policy, problem } = useWorkspacePolicy(projectId);

  if (problem) return <p className="work-area__error" role="alert" data-testid="workspace-policy-error">{problem}</p>;
  if (!policy) return <p className="agents-area__hint" role="status">{policyText(locale, "Loading the Workspace policy…")}</p>;

  const adminLink = policy.canEdit ? onOpenAdminTab : undefined;
  return (
    <div className="workspace-policy" data-testid="workspace-policy">
      <ClassificationSection policy={policy} adminLink={adminLink} />

      <WorkspacePlatformPolicies workspaceId={projectId} policies={policy.platformPolicies} onOpenAdminTab={adminLink} />

      <ModelsAndBudgetsSection policy={policy} adminLink={adminLink} />

      <ToolRulesSection policy={policy} />

      <ConnectorsSection connectors={policy.connectors} />
    </div>
  );
}
