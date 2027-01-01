import { text as t, useLocale } from "../../../i18n/index";
import type { VersionsView } from "./classificationVersionsModel";
import { draftBarText, stateBadge } from "./classificationVersionsModel";

// The draft bar (mock): what the open draft changes and the next step of its review.
export function ClassificationDraftBar({ view, busy, onReview, onSubmit, onDiscard, onApprove, onReject }: {
  view: VersionsView;
  busy: boolean;
  onReview: () => void;
  onSubmit: () => void;
  onDiscard: () => void;
  onApprove: () => void;
  onReject: () => void;
}) {
  const locale = useLocale();
  const draft = view.draft;
  const inReview = draft?.state === "in_review";
  const badge = stateBadge(inReview ? "in_review" : "draft", locale);
  const submitText = t(locale, "Submit for review", "Zur Prüfung einreichen");
  return (
    <div className="sk-draftbar" data-testid="classification-draftbar">
      <div className="sk-row">
        <span className={`work-badge ${badge.badge}`}>{badge.label}</span>
        <span data-testid="classification-draft-text"><strong>{draftBarText(view, locale)}</strong></span>
      </div>
      <div className="sk-row">
        <button type="button" className="admin-panel__action-btn" onClick={onReview}>{t(locale, "Review changes", "Änderungen ansehen")}</button>
        {draft && !inReview ? (
          <>
            <button type="button" className="admin-panel__action-btn" disabled={busy} data-testid="classification-discard" onClick={onDiscard}>{t(locale, "Discard", "Verwerfen")}</button>
            <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={busy || !draft.changes.length}
              data-testid="classification-submit" onClick={onSubmit}>{submitText}</button>
          </>
        ) : null}
        {inReview ? (
          <>
            <button type="button" className="admin-panel__action-btn" disabled={busy} data-testid="classification-withdraw" onClick={onDiscard}>{t(locale, "Withdraw", "Zurückziehen")}</button>
            {draft?.review?.canApprove ? (
              <>
                <button type="button" className="admin-panel__action-btn" disabled={busy} data-testid="classification-reject" onClick={onReject}>{t(locale, "Reject", "Ablehnen")}</button>
                <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={busy}
                  data-testid="classification-approve" onClick={onApprove}>{t(locale, "Approve and publish", "Genehmigen und veröffentlichen")}</button>
              </>
            ) : null}
          </>
        ) : null}
        {!draft ? (
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled data-testid="classification-submit">
            {submitText}
          </button>
        ) : null}
      </div>
    </div>
  );
}
