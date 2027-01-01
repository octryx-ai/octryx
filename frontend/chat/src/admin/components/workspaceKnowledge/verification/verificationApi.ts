import { knowledgeBase, request } from "../../../../features/workspaceKnowledge/workspaceKnowledgeRequest";

// Human-confirmed corrections of statements and whether their cited source still supports them (admin or owner only).
export type VerificationReason = "changed" | "expired" | "current" | "retired";

export type VerificationItem = {
  id: string;
  quote: string;
  correction: string;
  evidence_key: string;
  // Null when the cited position no longer exists in the current source.
  current_key: string | null;
  reason: VerificationReason;
  reviewer: string | null;
  valid_until: string | null;
  version: string;
};

export type VerificationPage = { items: VerificationItem[]; next_cursor: string | null };

export type VerificationEvidence = {
  previous: string | null;
  current: string | null;
  current_key: string | null;
  version: string;
};

// `version` is the one the person saw; the backend refuses it once the case has moved on.
export type VerificationReview =
  | { version: string; action: "verify"; valid_until: string }
  | { version: string; action: "retire" | "claim" };

export type VerificationCheckState = "matched" | "contradicted" | "inconclusive";

function verificationsBase(workspaceId: string): string {
  return `${knowledgeBase(workspaceId)}/verifications`;
}

function caseUrl(workspaceId: string, id: string): string {
  return `${verificationsBase(workspaceId)}/${encodeURIComponent(id)}`;
}

export const verificationApi = {
  list: (workspaceId: string, cursor: string | null) =>
    request<VerificationPage>(`${verificationsBase(workspaceId)}${cursor ? `?${new URLSearchParams({ cursor })}` : ""}`),
  evidence: (workspaceId: string, id: string) =>
    request<VerificationEvidence>(`${caseUrl(workspaceId, id)}/evidence`),
  review: (workspaceId: string, id: string, review: VerificationReview) =>
    request<VerificationItem>(`${caseUrl(workspaceId, id)}/review`, { method: "POST", body: JSON.stringify(review) }),
  check: (workspaceId: string, id: string, answer: string) =>
    request<{ state: VerificationCheckState }>(`${caseUrl(workspaceId, id)}/check`, { method: "POST", body: JSON.stringify({ answer }) }),
};
