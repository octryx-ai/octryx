import { useCallback, useEffect, useState } from "react";

import { text, useLocale, type Locale } from "../../i18n/index";
import { applyReviewerOverride, loadReviewerRecommendations } from "./workChangePlanApi";
import { itemTime } from "./WorkItemDetailText";
import type { WorkItem } from "./workItemTypes";
import type { WorkReviewerCandidate, WorkReviewerRecommendationPayload } from "./workPullRequestTypes";
import { Badge } from "./WorkAreaViews";

// Reviewer suggestions: the touched repositories' declared default reviewers and owners (Settings →
// Workspace → Repositories), then the Workspace members. A name that is no member stays a named suggestion.
const MISSING_TEXT: Record<string, readonly [english: string, german: string]> = {
  change_units: ["Plan the change units first; reviewers follow the repositories they touch.",
    "Zuerst die Änderungseinheiten planen; die Reviewer ergeben sich aus den betroffenen Repositories."],
  repository_owners: ["No owner or default reviewer is declared for the touched repositories (Settings → Workspace → Repositories).",
    "Für die betroffenen Repositories sind weder Verantwortliche noch Standard-Reviewer hinterlegt (Settings → Workspace → Repositories)."],
};

const candidateKey = (candidate: WorkReviewerCandidate) => candidate.user_id || `name:${candidate.display_name}`;

function missingText(locale: Locale, code: string): string {
  const known = MISSING_TEXT[code];
  return known ? text(locale, known[0], known[1]) : code;
}

type Failure = { during: "load" | "save"; message: string };

function failureText(locale: Locale, failure: Failure): string {
  if (failure.message) return failure.message;
  return failure.during === "load"
    ? text(locale, "Failed to load reviewer recommendations", "Die empfohlenen Reviewer konnten nicht geladen werden")
    : text(locale, "Failed to save reviewer override", "Die Auswahl konnte nicht gespeichert werden");
}

function useReviewerRecommendations(workItemId: string) {
  const [payload, setPayload] = useState<WorkReviewerRecommendationPayload | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [savingKey, setSavingKey] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setFailure(null);
    try {
      setPayload(await loadReviewerRecommendations(workItemId));
    } catch (err) {
      setFailure({ during: "load", message: err instanceof Error ? err.message : "" });
    }
  }, [workItemId]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  async function selectReviewer(candidate: WorkReviewerCandidate) {
    setSavingKey(candidateKey(candidate));
    setFailure(null);
    try {
      await applyReviewerOverride({
        workItemId,
        selectedUserId: candidate.user_id ?? null,
        selectedReviewer: candidate.display_name,
        reason: "Selected from Work Item reviewer recommendations.",
        evidence: { score: candidate.score, evidence: candidate.evidence },
      });
      await refresh();
    } catch (err) {
      setFailure({ during: "save", message: err instanceof Error ? err.message : "" });
    } finally {
      setSavingKey(null);
    }
  }

  return { payload, failure, savingKey, selectReviewer };
}

export function WorkReviewerRecommendations({ item }: { item: WorkItem }) {
  const locale = useLocale();
  const { payload, failure, savingKey, selectReviewer } = useReviewerRecommendations(item.id);

  const problem = failure ? <p className="work-area__error" role="alert">{failureText(locale, failure)}</p> : null;
  if (!payload) {
    return problem ?? (
      <p className="work-detail__empty" role="status">
        {text(locale, "Loading reviewer recommendations…", "Empfohlene Reviewer werden geladen…")}
      </p>
    );
  }
  if (payload.missing_setup.length > 0) {
    return <p className="work-detail__empty">{payload.missing_setup.map((code) => missingText(locale, code)).join(" ")}</p>;
  }
  // A failed save keeps the list, so the choice can be made again.
  return (
    <div className="work-reviewers">
      {problem}
      <SelectedReviewers overrides={payload.overrides} locale={locale} />
      <div className="work-reviewers__list">
        {payload.recommendations.slice(0, 5).map((candidate) => (
          <ReviewerCard key={candidateKey(candidate)} candidate={candidate} saving={savingKey === candidateKey(candidate)}
            onSelect={() => void selectReviewer(candidate)} locale={locale} />
        ))}
      </div>
    </div>
  );
}

function SelectedReviewers({ overrides, locale }: { overrides: WorkReviewerRecommendationPayload["overrides"]; locale: Locale }) {
  if (!overrides.length) return null;
  return (
    <div className="work-reviewers__overrides">
      <h4>{text(locale, "Selected reviewers", "Ausgewählte Reviewer")}</h4>
      {overrides.map((override) => (
        <div key={override.id}>
          <strong>{override.selected_reviewer}</strong>
          <span>{override.reason || text(locale, "No reason captured.", "Kein Grund erfasst.")}</span>
          <span>{itemTime(locale, override.created_at)}</span>
        </div>
      ))}
    </div>
  );
}

function ReviewerCard({ candidate, saving, onSelect, locale }: {
  candidate: WorkReviewerCandidate; saving: boolean; onSelect: () => void; locale: Locale;
}) {
  const who = candidate.user_id
    ? candidate.primary_email || text(locale, "Workspace member", "Mitglied des Workspace")
    : text(locale, "Declared name, not a Workspace member", "Hinterlegter Name, kein Mitglied des Workspace");
  return (
    <article className="work-reviewer-card">
      <header>
        <div>
          <strong>{candidate.display_name}</strong>
          <span>{who}</span>
        </div>
        <Badge value={`${text(locale, "score", "Wertung")} ${candidate.score}`} />
      </header>
      <div className="work-reviewer-card__meta">
        {candidate.approval_roles.map((role) => <span key={role}>{role}</span>)}
        {candidate.scm_username ? <span>{candidate.scm_username}</span> : null}
      </div>
      <ul className="work-reviewer-card__evidence">
        {candidate.evidence.slice(0, 4).map((entry) => (
          <li key={`${entry.kind}-${entry.reason}`}>
            <span>{entry.points > 0 ? `+${entry.points}` : entry.points}</span>
            {entry.reason}
          </li>
        ))}
      </ul>
      <button type="button" className="work-area__button" onClick={onSelect} disabled={saving}>
        {saving ? text(locale, "Selecting…", "Wird ausgewählt…") : text(locale, "Select reviewer", "Reviewer auswählen")}
      </button>
    </article>
  );
}
