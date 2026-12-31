// The file review workspace of a coding session: the recorded change, files, review events, the editor and the feedback form.
import type { ReactNode } from "react";

import { text, useLocale } from "../../i18n/index";
import type { WorkChangePlan } from "../work/workChangePlanTypes";
import type { CodingSessionDetailData, CodingSessionSummary } from "./codingTypes";
import { ReviewImpact } from "./changes/ReviewImpact";
import type { ChangeOrigin } from "./changes/reviewTargets";
import { ChangeDiff } from "./changes/ChangeDiff";
import { ChangeSourcePanel } from "./changes/ChangeSourcePanel";
import { ReviewFileGroups } from "./changes/ReviewFileGroups";
import { reviewFileView, useReviewWorkspaceState } from "./codingReviewFeedback";
import type { ReviewMemoryStore } from "./codingReviewMemory";
import { buildFeedbackContext } from "./codingReviewWorkspaceModel";
import { CodingReviewPlanContext } from "./CodingReviewPlanContext";
import { ReviewEditor, ReviewFeedbackContext, ReviewFeedbackForm } from "./CodingReviewWorkspaceParts";

type CodingReviewWorkspaceProps = {
  session: CodingSessionSummary;
  detail: CodingSessionDetailData | null;
  latestPlan: WorkChangePlan | null;
  // Opens the Reviews tab, where the review decision is recorded.
  onOpenReviews?: () => void;
  // Keeps drafts and saved feedback while this workspace is closed.
  memory?: ReviewMemoryStore;
};

function EarlierDraft({ origin }: { origin: ChangeOrigin }) {
  const locale = useLocale();
  return (
    <p className="coding-changes__note" role="status">
      {text(locale, "Draft for an earlier selection", "Entwurf für eine frühere Auswahl")} · {origin.repository}
      {" · "}<code>{origin.revision.slice(0, 19)}</code>{" "}
      {text(locale, "To use this text on another revision, copy it to a new comment.",
        "Um den Text für eine andere Revision zu verwenden, kopiere ihn in einen neuen Kommentar.")}
    </p>
  );
}

function NoReviewFiles({ reviewsLink }: { reviewsLink: ReactNode }) {
  const locale = useLocale();
  return (
    <div className="work-empty">
      <div className="work-empty__eyebrow">{text(locale, "No files", "Keine Dateien")}</div>
      <h2>{text(locale, "No changed or planned file is available for file feedback.", "Keine geänderte oder geplante Datei für Datei-Feedback verfügbar.")}</h2>
      <p>
        {text(locale, "File comments need a changed or planned file. A review decision needs none.",
          "Dateikommentare brauchen eine geänderte oder geplante Datei. Eine Review-Entscheidung braucht keine.")}
      </p>
      {reviewsLink}
    </div>
  );
}

// The decision itself lives in Reviews; Changes only points there.
function ReviewsLink({ onOpenReviews }: { onOpenReviews: () => void }) {
  const locale = useLocale();
  return (
    <p className="work-detail__empty">
      {text(locale, "Approve, request changes or reject the work in Reviews.", "Die Arbeit in Reviews freigeben, Änderungen anfordern oder ablehnen.")}{" "}
      <button type="button" className="work-area__button" onClick={onOpenReviews}>{text(locale, "Open Reviews", "Reviews öffnen")}</button>
    </p>
  );
}

export function CodingReviewWorkspace({ session, detail, latestPlan, onOpenReviews, memory }: CodingReviewWorkspaceProps) {
  const locale = useLocale();
  const { changes, view: change, groups, events, target, setTarget, form, setForm, draftKeys, saving, save, failed } =
    useReviewWorkspaceState(session, detail, latestPlan, memory);

  const view = reviewFileView(detail?.changeUnits || [], events, target, form);
  const { selectedChangeUnit, fileEvents, capturedSource, canSave } = view;
  const feedbackContext = buildFeedbackContext(events, detail?.reviewEventsPayload?.agent_feedback_context);
  const manualEdit = form.eventType === "manual_edit";
  // Beside a real diff the editor only appears for what the diff cannot show: captured source or a human edit.
  const showEditor = !target?.file || view.shownSource.state === "captured" || Boolean(view.latestHumanEdit) || manualEdit;

  async function saveFeedback() {
    if (!target || !canSave || saving) {
      return;
    }
    await save({ sessionId: session.id, target, changeUnitId: selectedChangeUnit?.id || null, capturedSource, form });
  }

  const reviewsLink = onOpenReviews ? <ReviewsLink onOpenReviews={onOpenReviews} /> : null;
  const error = failed ? failed.message || text(locale, "Feedback could not be saved.", "Feedback konnte nicht gespeichert werden.") : null;

  return (
    <div className="coding-review-area">
      <ChangeSourcePanel changes={changes} />
      {change ? <ReviewImpact key={change.revision} workspaceId={session.workItem?.project_id}
        file={target?.file} origin={target?.origin} change={change} /> : null}
      {target ? (
        <div className="coding-review" aria-label="Coding Review Workspace">
          <ReviewFileGroups groups={groups} changeShown={change !== null} runId={changes.runId} events={events} fileEvents={fileEvents}
            origin={target.origin} draftKeys={draftKeys} selectedKey={target.key} onSelect={setTarget} />

          <div className="coding-review__editor">
            {target.origin && !target.file ? <EarlierDraft origin={target.origin} /> : null}
            {target.file && target.origin ? <ChangeDiff key={target.key} file={target.file} origin={target.origin} planned={target.planned} /> : null}
            {showEditor && !(target?.origin && !target.file) ? (
              <ReviewEditor session={session} selectedFile={target.path} repository={target.origin?.repository ?? null}
                selectedChangeUnit={selectedChangeUnit} latestHumanEdit={view.latestHumanEdit} manualEdit={manualEdit}
                capturedSource={view.shownSource} fromOtherRevision={view.fromOtherRevision} modifiedContent={view.modifiedContent} />
            ) : null}
          </div>

          <aside className="coding-review__feedback" aria-label={text(locale, "Agent feedback context", "Feedback-Kontext für den Agenten")}>
            <CodingReviewPlanContext workItemId={session.id} plan={latestPlan} scope={selectedChangeUnit?.scope ?? ""} />

            <ReviewFeedbackContext feedbackContext={feedbackContext} />

            {reviewsLink}

            <ReviewFeedbackForm form={form} setForm={setForm} saving={saving} error={error} canSave={canSave} onSave={saveFeedback} />
          </aside>
        </div>
      ) : <NoReviewFiles reviewsLink={reviewsLink} />}
    </div>
  );
}
