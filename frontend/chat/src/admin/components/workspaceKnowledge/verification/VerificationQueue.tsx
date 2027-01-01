import { useState } from "react";
import { useLocale } from "../../../../i18n/index";
import { EmptyLine } from "../../../../layout/EmptyLine";
import { StackedTable } from "../KnowledgeFeedbackTables";
import { KnowledgeNotice } from "../KnowledgeNotice";
import { useVerificationQueue } from "./useVerificationQueue";
import type { ReviewFailure } from "./useVerificationReview";
import type { VerificationItem } from "./verificationApi";
import { verificationCopy } from "./verificationCopy";
import { VerificationDay, VerificationStatus } from "./VerificationFacts";
import { VerificationReviewPanel } from "./VerificationReviewPanel";
import "./verification.css";

/** Folded; the queue exists only while it is open, so a hidden one never requests anything. */
export function VerificationSection({ workspaceId }: { workspaceId: string }) {
  const copy = verificationCopy(useLocale());
  const [open, setOpen] = useState(false);
  return (
    <details className="knowledge-verification" data-testid="verification-queue"
      onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>{copy.title}</summary>
      {open ? <VerificationQueue workspaceId={workspaceId} /> : null}
    </details>
  );
}

function VerificationQueue({ workspaceId }: { workspaceId: string }) {
  const copy = verificationCopy(useLocale());
  const { items, nextCursor, loading, problem, lost, load, replace, restart } = useVerificationQueue(workspaceId);
  const [selected, setSelected] = useState<VerificationItem | null>(null);
  // `quote` names the case, except after lost access, when its text may no longer be shown.
  const [failure, setFailure] = useState<(ReviewFailure & { quote: string }) | null>(null);
  if (lost && selected) setSelected(null);
  // A reloaded list may not hold the open case any more; the panel then keeps the version it has.
  const shown = selected && (items?.find((item) => item.id === selected.id) ?? selected);
  const refresh = () => { setFailure(null); void load(null); };
  const review = (item: VerificationItem) => { setFailure(null); setSelected(item); };
  const change = (next: VerificationItem) => {
    replace(next);
    setSelected((open) => (open?.id === next.id ? next : open));
  };
  const fail = (item: VerificationItem, next: ReviewFailure) => {
    setFailure({ ...next, quote: next.lost ? "" : `${item.quote}: ` });
    if (!next.lost) return;
    setSelected((open) => (open?.id === item.id ? null : open));
    restart();
  };
  return (
    <div className="knowledge-page__block" aria-busy={loading}>
      <p className="knowledge-page__text">{copy.intro}</p>
      {failure ? <KnowledgeNotice notice={{ error: true, text: `${failure.quote}${copy.failed(failure.action, failure.problem)}` }} /> : null}
      {problem ? <KnowledgeNotice notice={{ error: true, text: problem }} /> : null}
      {loading ? <p className="admin-panel__hint" role="status">{copy.loading}</p> : null}
      {items?.length ? <VerificationTable items={items} onReview={review} /> : null}
      {items?.length === 0 && !nextCursor && !loading && !problem ? <EmptyLine text={copy.empty} testId="verification-empty" /> : null}
      <div className="phase20-sources__actions">
        {nextCursor ? (
          <button type="button" className="admin-panel__action-btn" disabled={loading} onClick={() => void load(nextCursor)}>{copy.more}</button>
        ) : null}
        <button type="button" className="admin-panel__action-btn" disabled={loading} onClick={refresh}
          data-testid="verification-refresh">{copy.refresh}</button>
      </div>
      {shown ? (
        <VerificationReviewPanel key={shown.id} workspaceId={workspaceId} item={shown} onChanged={change}
          onFailed={(next) => fail(shown, next)} onClose={() => setSelected(null)} onRefresh={() => { setSelected(null); refresh(); }} />
      ) : null}
    </div>
  );
}

function VerificationTable({ items, onReview }: { items: VerificationItem[]; onReview: (item: VerificationItem) => void }) {
  const copy = verificationCopy(useLocale());
  return (
    <StackedTable caption={copy.title} labels={[copy.status, copy.correction, copy.reviewer, copy.validUntil, copy.action]}>
      {items.map((item) => (
        <tr key={item.id} role="row">
          <td role="cell" data-label={copy.status}><VerificationStatus reason={item.reason} /></td>
          <td role="cell" data-label={copy.correction}>
            <div className="knowledge-verification__excerpt admin-panel__muted">{item.quote}</div>
            <div className="knowledge-verification__excerpt">{item.correction}</div>
          </td>
          <td role="cell" data-label={copy.reviewer}>{item.reviewer ?? copy.noReviewer}</td>
          <td role="cell" data-label={copy.validUntil}><VerificationDay value={item.valid_until} /></td>
          <td role="cell" data-label={copy.action}>
            <button type="button" className="admin-panel__action-btn" aria-label={copy.reviewOf(item.quote)}
              onClick={() => onReview(item)}>{copy.review}</button>
          </td>
        </tr>
      ))}
    </StackedTable>
  );
}
