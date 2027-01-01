// The coding execution trace's steps (source, plan, workspace, agent run, changes, validation, delivery) from the run's evidence.
import { text, type Locale } from "../../i18n/index";
import type { CodingApprovalEvidence, CodingSessionDetailData, CodingSessionSummary, CodingValidationEvidence } from "./codingTypes";
import { recordValue } from "./codingSessionValues";
import {
  codingApprovalEvidence,
  codingValidationEvidence,
  plannedCheckCount,
  validationStatusWord,
  validationTone,
} from "./codingEvidenceModel";
import { detailText } from "./codingDetailGerman";
import { approvalText, countText, statusText, toolCallsText, validationText } from "./codingDetailText";
import {
  branchLinksFromUnits,
  compactUrlLabel,
  repositoryLinksFromPlan,
  stringValue,
  uniqueStrings,
  workspaceRecords,
  workspaceStatus,
  type TraceLink,
} from "./codingTraceEvidence";
import { sourceTabLabel } from "../work/incident/workSourceModel";
import type { WorkChangePlan } from "../work/workChangePlanTypes";

export { isHttpUrl } from "./codingTraceEvidence";

type TraceTone = "active" | "running" | "attention" | "danger" | "neutral";

export type TraceStep = {
  key: string;
  label: string;
  status: string;
  tone: TraceTone;
  summary: string;
  meta: string[];
  links: Array<{ label: string; href?: string | null }>;
};

export function buildTraceSteps(
  session: CodingSessionSummary,
  detail: CodingSessionDetailData | null,
  latestPlan: WorkChangePlan | null,
  locale: Locale = "en",
): TraceStep[] {
  const pullRequestLinks = session.pullRequests.map((href) => ({ label: compactUrlLabel(href), href }));
  // Recorded results and tool events only; a measured zero stays zero and planned checks never count.
  const sourceFields = recordValue(session.workItem.source_fields);
  const validation = codingValidationEvidence(sourceFields, latestPlan, detail?.observability || null);
  const approvals = codingApprovalEvidence(sourceFields, latestPlan);
  return [
    sourceStep(session, locale),
    planStep(session, latestPlan, locale),
    workspaceStep(session, detail, latestPlan, locale),
    agentStep(session, detail, locale),
    changesStep(session, detail, latestPlan, locale),
    validationStep(validation, latestPlan, locale),
    deliveryStep(session, detail, approvals, pullRequestLinks, locale),
  ];
}

// The system this item came from, as recorded on it.
function sourceName(session: CodingSessionSummary, locale: Locale): string {
  return detailText(locale, sourceTabLabel(session.workItem.source_type));
}

function sourceStep(session: CodingSessionSummary, locale: Locale): TraceStep {
  return {
    key: "source",
    label: detailText(locale, "Source task"),
    // The source's own status is its team's word and stays as recorded.
    status: session.workItem.source_status || session.workItem.work_state || statusText(locale, "imported"),
    tone: session.workItem.source_url ? "active" : "neutral",
    summary: session.title,
    meta: [
      `${sourceName(session, locale)} ${session.workItem.source_project_key || "-"}`,
      `${text(locale, "Assignee", "Zuständig:")} ${session.workItem.assignee || text(locale, "unassigned", "niemand")}`,
      `Labels ${(session.workItem.labels || []).join(", ") || "-"}`,
    ],
    links: [{ label: detailText(locale, "Open source"), href: session.workItem.source_url }],
  };
}

function planStep(session: CodingSessionSummary, latestPlan: WorkChangePlan | null, locale: Locale): TraceStep {
  const repositories = latestPlan?.affected_repositories.length || session.repositories.length;
  const files = latestPlan?.planned_files.length || session.plannedFileCount;
  const checks = plannedCheckCount(latestPlan);
  return {
    key: "plan",
    label: detailText(locale, "Work plan"),
    status: statusText(locale, latestPlan?.status || "missing"),
    tone: latestPlan?.status === "approved" ? "active" : latestPlan ? "attention" : "neutral",
    summary: latestPlan ? `${latestPlan.title} · v${latestPlan.version}` : detailText(locale, "No Change Plan evidence captured."),
    meta: [
      text(locale, `${repositories} repositories`, `${repositories} ${repositories === 1 ? "Repository" : "Repositorys"}`),
      text(locale, `${files} planned files`, `${files} geplante ${files === 1 ? "Datei" : "Dateien"}`),
      text(locale, `${checks} planned checks`, `${checks} geplante ${checks === 1 ? "Prüfung" : "Prüfungen"}`),
    ],
    links: [],
  };
}

function workspaceStep(
  session: CodingSessionSummary,
  detail: CodingSessionDetailData | null,
  latestPlan: WorkChangePlan | null,
  locale: Locale,
): TraceStep {
  const workspaces = workspaceRecords(detail);
  const count = workspaces.length;
  return {
    key: "workspace",
    label: detailText(locale, "Workspace & branch"),
    status: statusText(locale, count ? workspaceStatus(workspaces) : "not prepared"),
    tone: workspaces.some((workspace) => workspace.status === "prepared") ? "active" : count ? "running" : "neutral",
    summary: count
      ? text(locale, `${count} workspace record${count === 1 ? "" : "s"} linked to this run.`,
        `${count} ${count === 1 ? "Arbeitsbereich" : "Arbeitsbereiche"} mit diesem Lauf verknüpft.`)
      : detailText(locale, "No isolated workspace evidence is linked yet."),
    // Prepared workspace branches are recorded; plan and Change Unit branches are only planned.
    meta: uniqueStrings([
      ...workspaces.map((workspace) => workspace.feature_branch || ""),
      ...session.repositories,
      ...session.branches.map((branch) => `${text(locale, "Planned", "Geplant")}: ${branch}`),
    ]).slice(0, 5),
    links: [...repositoryLinksFromPlan(latestPlan), ...branchLinksFromUnits(detail, latestPlan)].slice(0, 6),
  };
}

function agentStep(session: CodingSessionSummary, detail: CodingSessionDetailData | null, locale: Locale): TraceStep {
  const { latestAgentSession } = session;
  const summary = detail?.observability?.summary;
  const failedTools = summary?.failed_tool_call_count || 0;
  return {
    key: "agent",
    label: detailText(locale, "Agent run"),
    status: statusText(locale, latestAgentSession?.run_status || latestAgentSession?.status || "not started"),
    tone: latestAgentSession ? (failedTools > 0 ? "attention" : "running") : "neutral",
    summary: summary
      ? `${summary.llm_call_count} ${text(locale, "LLM calls", "LLM-Aufrufe")} · ${countText(locale, summary.total_tokens)} ${text(locale, "tokens", "Tokens")} · $${summary.total_cost}`
      : detailText(locale, "No runtime observability linked yet."),
    meta: summary
      ? [
        `${summary.tool_call_count} ${text(locale, "tool calls", "Tool-Aufrufe")}`,
        `${summary.repeated_tool_call_count} ${text(locale, "repeated", "wiederholt")}`,
        `${failedTools} ${text(locale, "failed tools", "fehlgeschlagene Tools")}`,
      ]
      : [],
    links: latestAgentSession ? [{ label: detailText(locale, "Open task chat"), href: latestAgentSession.chat_url }] : [],
  };
}

function changesStep(
  session: CodingSessionSummary,
  detail: CodingSessionDetailData | null,
  latestPlan: WorkChangePlan | null,
  locale: Locale,
): TraceStep {
  const mutationEvents = detail?.observability?.summary.mutation_event_count || 0;
  const hasPullRequest = session.pullRequests.length > 0;
  // Mutation-type tool calls are classified by tool name; they are calls, not a delivered change.
  const status = hasPullRequest ? "PR linked" : mutationEvents > 0 ? "tool calls recorded" : session.plannedFileCount > 0 ? "planned" : "pending";
  return {
    key: "changes",
    label: detailText(locale, "Changes"),
    status: statusText(locale, status),
    tone: hasPullRequest ? "active" : mutationEvents > 0 || session.plannedFileCount > 0 ? "running" : "neutral",
    summary: mutationEvents > 0
      ? text(locale, `${mutationEvents} mutation-type tool call${mutationEvents === 1 ? "" : "s"} recorded.`,
        `${mutationEvents} ${mutationEvents === 1 ? "ändernder Tool-Aufruf" : "ändernde Tool-Aufrufe"} erfasst.`)
      : detailText(locale, "No mutation tool call is recorded yet."),
    meta: uniqueStrings([
      ...((latestPlan?.planned_files || []).map((entry) => stringValue(recordValue(entry)?.path || recordValue(entry)?.file))),
      ...(detail?.changeUnits || []).flatMap((unit) => unit.expected_paths),
    ]).slice(0, 6),
    links: [],
  };
}

function validationStep(validation: CodingValidationEvidence, latestPlan: WorkChangePlan | null, locale: Locale): TraceStep {
  return {
    key: "validation",
    label: detailText(locale, "Validation"),
    status: statusText(locale, validationStatusWord(validation)),
    tone: validationTone(validation),
    summary: validationText(locale, validation),
    meta: [
      ...(latestPlan?.validation_plan || []).map((entry) => {
        const check = typeof entry === "string" ? entry : stringValue(recordValue(entry)?.command || recordValue(entry)?.name);
        return check ? `${text(locale, "Planned", "Geplant")}: ${check}` : "";
      }),
      toolCallsText(locale, validation) || "",
    ].filter(Boolean).slice(0, 5),
    links: [],
  };
}

function deliverySummary(locale: Locale, links: number, blockers: number): string {
  if (links) {
    return text(locale, `${links} pull request link${links === 1 ? "" : "s"} captured.`,
      `${links} Pull-Request-Link${links === 1 ? "" : "s"} erfasst.`);
  }
  return blockers > 0
    ? text(locale, `${blockers} blocker${blockers === 1 ? "" : "s"} before delivery.`,
      `${blockers} ${blockers === 1 ? "Hindernis" : "Hindernisse"} vor der Auslieferung.`)
    : detailText(locale, "No PR or blocker outcome captured yet.");
}

function deliveryStep(
  session: CodingSessionSummary,
  detail: CodingSessionDetailData | null,
  approvals: CodingApprovalEvidence,
  pullRequestLinks: TraceLink[],
  locale: Locale,
): TraceStep {
  const blocked = session.blockerCount > 0;
  return {
    key: "delivery",
    label: detailText(locale, "Delivery"),
    status: statusText(locale, pullRequestLinks.length ? "PR linked" : blocked ? "blocked" : "pending"),
    tone: pullRequestLinks.length ? "active" : blocked ? "attention" : "neutral",
    summary: deliverySummary(locale, pullRequestLinks.length, session.blockerCount),
    meta: [
      `${text(locale, "Recommended reviewers", "Empfohlene Prüfer:")} ${(detail?.reviewerPayload?.recommendations || []).length}`,
      `${text(locale, "Approvals", "Freigaben:")} ${approvalText(locale, approvals)}`,
    ],
    links: pullRequestLinks,
  };
}
