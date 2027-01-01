import { useEffect, useRef, useState } from "react";
import { ConfirmDialog } from "../../../../features/confirm/ConfirmDialog";
import { useLocale } from "../../../../i18n/index";
import { SidePanel } from "../../../../layout/SidePanel";
import { KnowledgeNotice } from "../KnowledgeNotice";
import type { ReviewFailure, ReviewOutcome } from "./useVerificationReview";
import { useVerificationReview } from "./useVerificationReview";
import type { VerificationEvidence, VerificationItem } from "./verificationApi";
import { verificationCopy } from "./verificationCopy";
import { VerificationFacts } from "./VerificationFacts";
import { VerificationCheckForm, VerificationRenewForm } from "./VerificationForms";
import { isOutdated, mayCheck, mayVerify } from "./verificationModel";

/** One correction: its statement, the cited passage then and now, and the reviewer's decision. */
export function VerificationReviewPanel({ workspaceId, item, onChanged, onFailed, onClose, onRefresh }: {
  workspaceId: string;
  item: VerificationItem;
  onChanged: (next: VerificationItem) => void;
  onFailed: (failure: ReviewFailure) => void;
  onClose: () => void;
  onRefresh: () => void;
}) {
  const copy = verificationCopy(useLocale());
  const { evidence, evidenceProblem, retry, busy, outcome, submit } = useVerificationReview(workspaceId, item, onChanged, onFailed);
  const [retiring, setRetiring] = useState(false);
  const { version } = item;
  const outdated = isOutdated(item, evidence) || (outcome !== null && "conflict" in outcome && outcome.conflict);
  const locked = busy || outdated;
  return (
    <SidePanel title={copy.panelTitle} onClose={onClose} testId="verification-review"
      footer={item.reason === "retired" ? null : (
        <>
          <button type="button" className="admin-panel__danger-btn" disabled={locked} onClick={() => setRetiring(true)}>{copy.retire}</button>
          <button type="button" className="admin-panel__action-btn" disabled={locked}
            onClick={() => void submit({ version, action: "claim" })}>{copy.claim}</button>
        </>
      )}>
      <div className="admin-panel__stack" aria-busy={busy}>
        <OutcomeNotice outcome={outcome} />
        {outdated ? <OutdatedNotice onRefresh={onRefresh} /> : null}
        <VerificationFacts item={item} />
        {evidenceProblem ? <EvidenceProblem text={evidenceProblem} onRetry={retry} /> : null}
        {!evidence && !evidenceProblem ? <p className="admin-panel__hint" role="status">{copy.evidenceLoading}</p> : null}
        {evidence ? <EvidenceComparison evidence={evidence} /> : null}
        {evidence && !outdated && item.reason !== "retired" && !mayVerify(item, evidence)
          ? <p className="knowledge-page__text" data-testid="verification-blocked">{copy.cannotVerify}</p> : null}
        {!outdated && mayVerify(item, evidence)
          ? <VerificationRenewForm key={`renew-${version}`} disabled={locked}
            onRenew={(validUntil) => void submit({ version, action: "verify", valid_until: validUntil })} /> : null}
        {!outdated && mayCheck(item)
          ? <VerificationCheckForm key={`check-${version}`} workspaceId={workspaceId} caseId={item.id}
            onLost={(problem) => onFailed({ action: "check", problem, lost: true })} /> : null}
      </div>
      {retiring ? (
        <ConfirmDialog title={copy.retireTitle} confirmLabel={copy.retireConfirm} onCancel={() => setRetiring(false)}
          onConfirm={() => { setRetiring(false); void submit({ version, action: "retire" }); }}>
          <p>{copy.retireBody}</p>
        </ConfirmDialog>
      ) : null}
    </SidePanel>
  );
}

// The control that was used may be gone after the decision, so the focus moves to its result and stays in the panel.
function OutcomeNotice({ outcome }: { outcome: ReviewOutcome | null }) {
  const copy = verificationCopy(useLocale());
  const target = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (outcome) target.current?.focus();
  }, [outcome]);
  if (!outcome) return null;
  const notice = "done" in outcome ? { error: false, text: copy.done(outcome.done) } : { error: true, text: outcome.problem };
  return <div ref={target} tabIndex={-1} className="knowledge-verification__outcome"><KnowledgeNotice notice={notice} /></div>;
}

function OutdatedNotice({ onRefresh }: { onRefresh: () => void }) {
  const copy = verificationCopy(useLocale());
  return (
    <div className="phase20-sources__callout phase20-sources__callout--attention" role="status" data-testid="verification-outdated">
      <span>{copy.outdated}</span>
      <div className="phase20-sources__actions">
        <button type="button" className="admin-panel__action-btn" onClick={onRefresh}>{copy.refreshList}</button>
      </div>
    </div>
  );
}

function EvidenceProblem({ text, onRetry }: { text: string; onRetry: () => void }) {
  const copy = verificationCopy(useLocale());
  return (
    <div>
      <KnowledgeNotice notice={{ error: true, text }} />
      <button type="button" className="admin-panel__action-btn" onClick={onRetry}>{copy.retry}</button>
    </div>
  );
}

function EvidenceComparison({ evidence }: { evidence: VerificationEvidence }) {
  const copy = verificationCopy(useLocale());
  return (
    <div className="knowledge-verification__compare" data-testid="verification-compare">
      <section className="knowledge-page__block" aria-label={copy.previous}>
        <h3 className="knowledge-page__subtitle">{copy.previous}</h3>
        <p className="phase20-sources__quote">{evidence.previous ?? copy.unavailableHistory}</p>
      </section>
      <section className="knowledge-page__block" aria-label={copy.current}>
        <h3 className="knowledge-page__subtitle">{copy.current}</h3>
        {evidence.current?.trim()
          ? <p className="phase20-sources__quote">{evidence.current}</p>
          : <p className="knowledge-page__text">{copy.noCurrent}</p>}
      </section>
    </div>
  );
}
