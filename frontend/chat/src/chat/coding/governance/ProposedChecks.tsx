import { useCallback, useEffect, useState } from "react";

import { DataTable, type DataTableColumn } from "../../../layout/DataTable";
import { SegmentedTabs } from "../../../layout/SegmentedTabs";
import { StatusLabel } from "../../../layout/StatusLabel";
import { ApproverSetting } from "./ApproverSetting";
import { ProposedCheckPanel } from "./ProposedCheckPanel";
import { useViewerId } from "./useViewerId";
import {
  evidenceText, isConvention, kindLabel, loadProposals, proofStatus, proposalTitle, stateStatus, type CheckProposal, type ProposalList,
  type ProposalState,
} from "./proposedChecksModel";

// Work › Coding rules › Lessons and checks (From Correction to Check): what the team corrected twice, as a convention
// or a check to approve. Hidden where the platform has no proposals yet (404 not_available).
export function ProposedChecks({ workspaceId }: { workspaceId: string }) {
  const [list, setList] = useState<ProposalList | null | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);
  const [state, setState] = useState<ProposalState>("proposed");
  const [openId, setOpenId] = useState<string | null>(null);

  const load = useCallback(async () => {
    try { setList(await loadProposals(workspaceId)); setError(null); } catch (failure) { setError((failure as Error).message); setList(null); }
  }, [workspaceId]);
  useEffect(() => { void load(); }, [load]);
  const viewerId = useViewerId();

  if (list === undefined && !error) return null;
  if (!list) return error ? <p role="alert" className="work-problems-line work-problems-line--problem">{error}</p> : null;
  const rows = list.items.filter((row) => row.state === state);
  const columns: DataTableColumn<CheckProposal>[] = [
    { key: "check", header: "Lesson", grow: true, minWidth: "14rem", render: (row) => <span title={row.message.what}>{proposalTitle(row)}</span> },
    { key: "kind", header: "Kind", nowrap: true,
      render: (row) => <span className="coding-rules__cell" data-label="Kind">{kindLabel(row.draft.kind)}</span> },
    { key: "evidence", header: "Evidence", nowrap: true, clip: "16rem",
      render: (row) => <span className="coding-rules__cell" data-label="Evidence">{evidenceText(row)}</span> },
    { key: "old", header: "Old instances", nowrap: true, align: "end",
      render: (row) => <span className="coding-rules__cell" data-label="Old instances">{isConvention(row) ? "–" : row.old_instances.count ?? 0}</span> },
    { key: "proof", header: "Proof", nowrap: true, render: (row) => {
      const proof = proofStatus(row.proof);
      return <StatusLabel label={proof.label} tone={proof.tone} title={proof.title} />;
    } },
    { key: "state", header: "State", nowrap: true, render: (row) => {
      const shown = stateStatus(row);
      return <StatusLabel label={shown.label} tone={shown.tone} testId={`proposed-check-state-${row.id}`} />;
    } },
  ];
  return <section className="coding-rules coding-rules__proposed" aria-labelledby="proposed-checks-title" data-testid="proposed-checks">
    <div className="coding-rules__proposed-head">
      <h2 id="proposed-checks-title" className="coding-rules__proposed-title">Lessons and checks</h2>
      <ApproverSetting workspaceId={workspaceId} mayChange={list.may_approve} onChanged={() => void load()} />
    </div>
    <p className="admin-panel__hint">A mistake the team corrected twice becomes a proposed convention. Once approved, agents get it
      in their contract and the reviewers check it. An approver can instead have the review model draft it as a check;
      the team can switch any of them off.</p>
    <SegmentedTabs label="Lessons and checks by state" idPrefix="proposed-checks" size="small" value={state}
      onChange={(key) => setState(key as ProposalState)} testId="proposed-checks-states"
      tabs={(["proposed", "approved", "rejected"] as ProposalState[]).map((key) => ({
        key, label: key[0].toUpperCase() + key.slice(1), count: list.counts[key] ?? 0 }))} />
    <DataTable label="Lessons and checks" columns={columns} rows={rows} rowKey={(row) => row.id} selectedKey={openId}
      onOpen={(row) => setOpenId(row.id)} testId="proposed-checks-table"
      empty={{ text: state === "proposed" ? "Nothing to decide: no correction has repeated yet." : `No ${state} checks.` }} />
    {openId ? <ProposedCheckPanel workspaceId={workspaceId} id={openId} viewerId={viewerId} mayApprove={list.may_approve}
      onClose={() => setOpenId(null)} onChanged={() => void load()} /> : null}
  </section>;
}
