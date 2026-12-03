"""The four-eyes decision on a proposed check."""

from __future__ import annotations

from typing import Any

STATE_PROPOSED, STATE_APPROVED, STATE_REJECTED = "proposed", "approved", "rejected"
MAX_REASON = 500


class CheckProposalRefusedError(Exception):
    def __init__(self, code: str, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def authors(proposal: dict[str, Any]) -> set[str]:
    people = {str(edit.get("by")) for edit in proposal.get("edits") or [] if edit.get("by")}
    author = proposal.get("author") or {}
    if author.get("kind") == "person" and author.get("user_id"):
        people.add(str(author["user_id"]))
    people.update(str(person) for person in dict(proposal.get("evidence") or {}).get("correctors") or [] if person)
    return people


# One wording for every refusal: the Workspace's approver_permission setting decides who approves, so no text may
# name a fixed role.
APPROVERS = ("this Workspace's check approvers (by default the Workspace owner; Work › Coding rules › Lessons and "
             "checks › Approvers names them)")


def approver_missing(what: str) -> CheckProposalRefusedError:
    return CheckProposalRefusedError("approver_permission_missing", f"Only {APPROVERS} may {what}; instead ask one "
                                     "of them.", 403)


def approve_refusal(proposal: dict[str, Any], *, user_id: str, may_approve: bool,
                    accept_unproven: bool) -> CheckProposalRefusedError | None:
    if proposal.get("state") != STATE_PROPOSED:
        return CheckProposalRefusedError("not_proposed",
                                         f"This check is {proposal.get('state')}; only a proposed check is approved.")
    if not may_approve:
        return approver_missing("approve checks")
    if user_id in authors(proposal):
        return CheckProposalRefusedError("four_eyes_required",
                       "You made or changed this proposal, so a second person approves it; instead ask another "
                       "approver.", 403)
    if (proposal.get("proof") or {}).get("state") not in ("proven", "not_applicable") and not accept_unproven:
        return CheckProposalRefusedError("proof_missing",
                       "The check is not proven yet (red on the past mistakes, green on clean code); instead wait "
                       "for the proof, or approve it explicitly without proof.")
    return None


def editable_refusal(proposal: dict[str, Any]) -> CheckProposalRefusedError | None:
    if proposal.get("state") != STATE_PROPOSED:
        return CheckProposalRefusedError("not_proposed",
                                         "Only a proposed check is changed; instead switch an approved one off.")
    return None


def instead_refusal(message: dict[str, Any]) -> CheckProposalRefusedError | None:
    if not str((message or {}).get("instead") or "").strip():
        return CheckProposalRefusedError("instead_required",
                                         "The message must say what to do instead; add the allowed alternative.",
                                         422)
    return None


def reason_refusal(reason: Any) -> CheckProposalRefusedError | None:
    text = str(reason or "").strip()
    if not text or len(text) > MAX_REASON:
        return CheckProposalRefusedError("reason_required", f"Say why, in 1 to {MAX_REASON} characters.", 422)
    return None


__all__ = ["APPROVERS", "MAX_REASON", "CheckProposalRefusedError", "STATE_APPROVED", "STATE_PROPOSED", "STATE_REJECTED",
           "approve_refusal", "approver_missing", "authors", "editable_refusal", "instead_refusal", "reason_refusal"]
