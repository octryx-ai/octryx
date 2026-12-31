import { useEffect, useRef, useState } from "react";
import { accessLost, failureText } from "./useVerificationQueue";
import { verificationApi } from "./verificationApi";
import type { VerificationEvidence, VerificationItem, VerificationReview } from "./verificationApi";

type LoadedEvidence = { key: string; evidence: VerificationEvidence | null; problem: string | null };

export type ReviewOutcome =
  | { done: VerificationReview["action"] }
  | { problem: string; conflict: boolean };

/** A failure the panel cannot show itself: it was closed, or access is lost and it must close. */
export type ReviewFailure = { action: VerificationReview["action"] | "check"; problem: string; lost: boolean };

const isConflict = (err: unknown) => (err as { status?: unknown } | null)?.status === 409;

// The source passages of exactly this version of the case; an answer for another case or version is never shown.
function useEvidence(workspaceId: string, item: VerificationItem) {
  const [loaded, setLoaded] = useState<LoadedEvidence | null>(null);
  const [attempt, setAttempt] = useState(0);
  const { id, version } = item;
  const key = JSON.stringify([workspaceId, id, version]);

  useEffect(() => {
    let active = true;
    setLoaded(null);
    verificationApi.evidence(workspaceId, id)
      .then((evidence) => { if (active) setLoaded({ key, evidence, problem: null }); })
      .catch((err: unknown) => { if (active) setLoaded({ key, evidence: null, problem: failureText(err) }); });
    return () => { active = false; };
  }, [workspaceId, id, key, attempt]);

  const shown = loaded?.key === key ? loaded : null;
  return { evidence: shown?.evidence ?? null, evidenceProblem: shown?.problem ?? null, retry: () => setAttempt((count) => count + 1) };
}

export function useVerificationReview(
  workspaceId: string, item: VerificationItem,
  onChanged: (next: VerificationItem) => void, onFailed: (failure: ReviewFailure) => void,
) {
  const evidence = useEvidence(workspaceId, item);
  const open = useRef(false);
  useEffect(() => {
    open.current = true;
    return () => { open.current = false; };
  }, []);
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<ReviewOutcome | null>(null);

  const submit = async (review: VerificationReview) => {
    setBusy(true);
    setOutcome(null);
    try {
      onChanged(await verificationApi.review(workspaceId, item.id, review));
      setOutcome({ done: review.action });
    } catch (err) {
      const problem = failureText(err);
      const lost = accessLost(err);
      if (lost || !open.current) onFailed({ action: review.action, problem, lost });
      else setOutcome({ problem, conflict: isConflict(err) });
    } finally {
      setBusy(false);
    }
  };

  return { ...evidence, busy, outcome, submit };
}
