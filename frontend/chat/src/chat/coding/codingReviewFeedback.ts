// The workspace state hook, the selected file's review view (its events, captured source, human edit) and the save of one feedback event.
import { useMemo, type SetStateAction } from "react";

import { createCodingReviewEvent } from "../work/workCodingApi";
import type { WorkChangePlan } from "../work/workChangePlanTypes";
import type { WorkChangeUnit } from "../work/workPullRequestTypes";
import type { WorkCodingReviewEvent } from "../work/workCodingReviewTypes";
import {
  allTargets, eventBasis, eventBelongsTo, openTarget, reviewGroups, unitForTarget, type ChangeOrigin, type ReviewTarget,
} from "./changes/reviewTargets";
import { useRunChanges } from "./changes/useRunChanges";
import type { CodingSessionDetailData, CodingSessionSummary } from "./codingTypes";
import { useReviewMemory, withSavedEvents, type ReviewMemoryStore } from "./codingReviewMemory";
import { latestCapturedSource, sourceEvidence, type CapturedSource } from "./codingReviewSource";
import { DEFAULT_FORM, feedbackFilesFirst, fileCandidates, isDraft, type ReviewFormState } from "./codingReviewWorkspaceModel";

const NO_EVENTS: WorkCodingReviewEvent[] = [];

type UpdateMemory = ReturnType<typeof useReviewMemory>[1];

/** Saves one feedback event; the session's memory records that it runs, and what it created or why it failed. */
async function saveToMemory(input: SaveInput, update: UpdateMemory) {
  const { target: place, form: sent } = input;
  update(() => ({ saving: true, failure: null }));
  try {
    const created = await saveReviewFeedback(input);
    update((current) => ({
      saved: [...current.saved, created],
      // Text typed while the save was running is a new draft and stays.
      drafts: current.drafts[place.key]?.form === sent
        ? { ...current.drafts, [place.key]: { target: place, form: DEFAULT_FORM } } : current.drafts,
    }));
  } catch (caught) {
    update(() => ({ failure: { key: place.key, message: caught instanceof Error ? caught.message : null } }));
  } finally {
    update(() => ({ saving: false }));
  }
}

// The workspace's recorded change, events, file choice and one feedback draft per file, so text written for one file is
// never saved to another, also not to the same path in another repository. An error belongs to the file whose save failed.
export function useReviewWorkspaceState(
  session: CodingSessionSummary,
  detail: CodingSessionDetailData | null,
  latestPlan: WorkChangePlan | null,
  store?: ReviewMemoryStore,
) {
  const changes = useRunChanges(session.id);
  const [{ saved, drafts, chosen, saving, failure }, update] = useReviewMemory(session.id, store);
  const loaded = detail?.reviewEventsPayload?.items || NO_EVENTS;
  const events = useMemo(() => withSavedEvents(loaded, saved), [loaded, saved]);
  // Ordered by the loaded feedback: a save does not move the file under the reviewer's pointer.
  const candidates = useMemo(
    () => feedbackFilesFirst(fileCandidates(session, detail?.changeUnits || [], latestPlan), loaded),
    [session, detail, latestPlan, loaded],
  );

  const view = changes.view.state === "ready" ? changes.view.value : null;
  const offered = changes.repositories.state === "ready" ? changes.repositories.value : null;
  const allRepositories = Boolean(offered?.complete) && changes.freshness !== "stale" && changes.freshness !== "failed"
    && offered?.repositories.length === changes.repositoryIds.length && view?.repository_count === changes.repositoryIds.length;
  const openDrafts = useMemo(() => Object.values(drafts).filter((draft) => isDraft(draft.form)).map((draft) => draft.target), [drafts]);
  const groups = useMemo(
    () => reviewGroups({ view, allRepositories, candidates, units: detail?.changeUnits || [], events, drafts: openDrafts }),
    [view, allRepositories, candidates, detail?.changeUnits, events, openDrafts],
  );
  const target = openTarget(allTargets(groups), chosen, events);

  const form = (target && drafts[target.key]?.form) ?? DEFAULT_FORM;
  const setForm = (next: SetStateAction<ReviewFormState>) => {
    if (!target) return;
    update((current) => {
      const before = current.drafts[target.key]?.form ?? DEFAULT_FORM;
      const written = { target, form: typeof next === "function" ? next(before) : next };
      // Writing about a file chooses it: a change that loads later does not move the reviewer to another one.
      return { chosen: target, drafts: { ...current.drafts, [target.key]: written } };
    });
  };
  const setTarget = (next: ReviewTarget) => update(() => ({ chosen: next }));
  const failed = failure !== null && failure.key === target?.key ? failure : null;

  const save = (input: SaveInput) => saveToMemory(input, update);

  return { changes, view, groups, events, target, setTarget, form, setForm,
    draftKeys: openDrafts.map((draft) => draft.key), saving, save, failed };
}

const lastHumanEdit = (events: WorkCodingReviewEvent[]) =>
  [...events].reverse().find((event) => event.event_type === "manual_edit" && event.updated_content);

export function reviewFileView(
  changeUnits: WorkChangeUnit[],
  events: WorkCodingReviewEvent[],
  target: ReviewTarget | null,
  form: ReviewFormState,
) {
  const selectedChangeUnit = unitForTarget(changeUnits, target);
  const fileEvents = target ? events.filter((event) => eventBelongsTo(event, target)) : [];
  const currentEvents = fileEvents.filter((event) => eventBasis(event, target?.origin ?? null) === "current");
  // Only source captured on exactly this change is evidence for a new save.
  const capturedSource = latestCapturedSource(currentEvents);
  // Older source and edits stay readable while nothing newer replaces them, but are marked as such.
  const showsCurrent = form.eventType === "manual_edit" || capturedSource.state === "captured" || Boolean(lastHumanEdit(currentEvents));
  const shownEvents = showsCurrent ? currentEvents : fileEvents;
  const shownSource = latestCapturedSource(shownEvents);
  const latestHumanEdit = lastHumanEdit(shownEvents);
  const fromOtherRevision = !showsCurrent && (shownSource.state === "captured" || Boolean(latestHumanEdit));
  const modifiedContent = form.eventType === "manual_edit" && form.updatedContent
    ? form.updatedContent
    : latestHumanEdit?.updated_content || (shownSource.state === "captured" ? shownSource.content : "");
  const detached = Boolean(target?.origin && !target.file);
  const canSave = Boolean(!detached && target?.path && form.body.trim() && (form.eventType !== "manual_edit" || form.updatedContent.trim()));
  return { selectedChangeUnit, fileEvents, capturedSource, shownSource, latestHumanEdit, fromOtherRevision, modifiedContent, canSave };
}

// The change the reviewer looked at. The hunks are no source: they never become `original_content`.
function originEvidence(origin: ChangeOrigin | null): Record<string, string | null> {
  if (!origin) return {};
  return { repository_id: origin.repositoryId, repository: origin.repository, change_run_id: origin.runId,
    change_revision: origin.revision, ...(origin.checkoutRevision ? { change_checkout_revision: origin.checkoutRevision } : {}),
    change_base: origin.base, change_head: origin.head };
}

type SaveInput = {
  sessionId: string;
  target: ReviewTarget;
  changeUnitId: string | null;
  capturedSource: CapturedSource;
  form: ReviewFormState;
};

function saveReviewFeedback({ sessionId, target, changeUnitId, capturedSource, form }: SaveInput) {
  const evidence = sourceEvidence(capturedSource);
  return createCodingReviewEvent(sessionId, {
    change_unit_id: changeUnitId,
    event_type: form.eventType,
    file_path: target.path,
    line_number: Number.parseInt(form.lineNumber, 10) || null,
    severity: form.severity,
    body: form.body.trim(),
    original_content: evidence.original_content,
    updated_content: form.eventType === "manual_edit" ? form.updatedContent : null,
    metadata: { source: "coding_review_workspace", ...evidence.metadata, ...originEvidence(target.origin) },
    agent_context: {
      source: "human_review",
      constraint:
        form.eventType === "manual_edit"
          ? `Preserve the human edit for ${target.path}${target.origin ? ` in ${target.origin.repository}` : ""}.`
          : "Resolve reviewer feedback before implementation closeout.",
    },
  });
}
