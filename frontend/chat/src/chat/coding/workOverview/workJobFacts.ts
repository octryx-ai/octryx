// What only a session's detail records: where the run executed, its cost and the validation tool calls.
import { stringValue } from "../codingDetailValues";
import { codingValidationEvidence } from "../codingEvidenceModel";
import { latestByVersion, recordValue } from "../codingSessionValues";
import type { CodingSessionDetailData, CodingSessionSummary, CodingValidationEvidence } from "../codingTypes";

export type WorkJobFacts = {
  // False when the read behind the fact failed: an outage is not the same as nothing recorded.
  runtimeRead: boolean;
  usageRead: boolean;
  runtime: string | null;
  cost: string | null;
  // By agent session id; a run without its own usage record has no entry.
  runCosts: ReadonlyMap<string, string>;
  validation: CodingValidationEvidence;
};

// While another job loads, the previous detail is still in state: every id it names must be this job's.
function belongsTo(detail: CodingSessionDetailData, workItemId: string): boolean {
  const owners = [
    detail.workItem?.id,
    detail.observability?.work_item_id,
    detail.pipelineTrace?.work_item_id,
    ...detail.changePlans.map((plan) => plan.work_item_id),
  ].filter(Boolean);
  return owners.length > 0 && owners.every((owner) => owner === workItemId);
}

// Without a usage event a zero is not a measured cost.
function recordedCost(usage: { events?: number; cost?: string } | null | undefined): string | null {
  const cost = String(usage?.cost ?? "").trim();
  return usage && (usage.events ?? 0) > 0 && cost !== "" && Number.isFinite(Number(cost)) ? `$${cost}` : null;
}

export function workJobFacts(session: CodingSessionSummary, detail: CodingSessionDetailData | null): WorkJobFacts | null {
  if (!detail || !belongsTo(detail, session.id)) return null;
  const runCosts = new Map<string, string>();
  (detail.observability?.usage?.by_session || []).forEach((bucket) => {
    const cost = recordedCost(bucket);
    if (bucket.session_id && cost) runCosts.set(bucket.session_id, cost);
  });
  const execution = recordValue(recordValue(detail.pipelineTrace?.run?.summary)?.execution_context);
  return {
    runtimeRead: detail.pipelineTrace !== null,
    usageRead: detail.observability !== null,
    runtime: stringValue(execution?.runtime).trim() || null,
    cost: recordedCost(detail.observability?.usage?.total),
    runCosts,
    validation: codingValidationEvidence(
      recordValue(session.workItem.source_fields), latestByVersion(detail.changePlans), detail.observability),
  };
}
