"""``@octryx ignore [reason]``: a finding closed on its pull request, and a convention proposed to the Workspace."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ...models import WorkflowRun
from ..workflow_runs.review.checks import CHECKS_KEY, check_of, from_a_check, is_check_finding, withheld_reason
from .comment_events import CommentEvent
from .starter import CONTEXT_KEY, WORKFLOW_KEY

NEAR_LINES = 3


async def last_posted(db: AsyncSession, project_id: str, repository: str, pr_id: str) -> WorkflowRun | None:
    rows = (await db.execute(select(WorkflowRun).where(
        WorkflowRun.project_id == project_id, WorkflowRun.workflow_key == WORKFLOW_KEY,
        WorkflowRun.repository == repository).order_by(WorkflowRun.created_at.desc()).limit(200))).scalars().all()
    return next((row for row in rows if str(dict(dict(row.context or {}).get(CONTEXT_KEY) or {}).get("pr_id")) ==
                 str(pr_id) and dict(dict(row.context or {}).get(CONTEXT_KEY) or {}).get("posted")), None)


def _same_check(check: dict[str, Any] | None, item: dict[str, Any], gone: dict[str, Any]) -> bool:
    # Equal findings of a check differ by their order only: in doubt which one was ignored, the finding stays open.
    return check is not None and check == gone.get("check") and (
        check["equal"] == 1 or item.get("line") == gone.get("line"))


def _still_holds(gone: dict[str, Any], checks: dict[str, Any]) -> bool:
    if not gone.get("check") or not checks:
        return True
    for issue in checks.get("issues") or []:
        if issue["check_id"] == gone["check"]["id"]:
            return _same_check({"id": issue["check_id"], "equal": issue.get("equal")}, issue, gone)
    return checks.get("status") == "incomplete"  # a complete check that no longer reports it: it was fixed


async def standing_ignores(db: AsyncSession, run: WorkflowRun, ignored: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # An ignore that stopped fitting once never applies again: its id may come back for an equal finding. The passes
    # since the last posted one count too, a paused or superseded pass hands nothing on.
    facts = dict(dict(run.context or {}).get(CONTEXT_KEY) or {})
    rows = (await db.execute(select(WorkflowRun).where(
        WorkflowRun.project_id == run.project_id, WorkflowRun.workflow_key == WORKFLOW_KEY,
        WorkflowRun.repository == run.repository, WorkflowRun.id != run.id, WorkflowRun.created_at <= run.created_at,
    ).order_by(WorkflowRun.created_at.desc()).limit(200))).scalars().all()
    passes = [run]
    for row in rows:
        earlier = dict(dict(row.context or {}).get(CONTEXT_KEY) or {})
        if str(earlier.get("pr_id")) != str(facts.get("pr_id")):
            continue
        if earlier.get("posted"):
            break
        passes.append(row)
    seen = [dict(dict(held or {}).get(CHECKS_KEY) or {}) for row in passes for held in (
        dict(row.context or {}).get("review"), dict(row.node_state or {}).get("pause"))]
    return [gone for gone in ignored if all(_still_holds(gone, checks) for checks in seen)]


def without_ignored(findings: list[dict[str, Any]], ignored: list[dict[str, Any]],
                    review: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    def closed(item: dict[str, Any]) -> bool:
        # A carried finding was open after the last pass: whoever ignored something did not ignore this one.
        if item.get("source") in ("caller_check", "ci") or item.get("carried"):
            return False
        check = check_of(review or {}, item)
        if check is not None or is_check_finding(item.get("id")):
            return any(_same_check(check, item, gone) for gone in ignored)
        for gone in ignored:
            if from_a_check(gone):
                continue  # it names the check's own finding only, never the reviewer's beside it
            if item.get("file") == gone.get("file") and type(item.get("line")) is int and type(
                    gone.get("line")) is int and abs(item["line"] - gone["line"]) <= NEAR_LINES:
                return True
        return False

    return [item for item in findings if not closed(item)]


async def _proposed(db: AsyncSession, project_id: str, signature_id: str) -> bool:
    from ...models import CheckProposal

    return (await db.execute(select(CheckProposal.id).where(
        CheckProposal.workspace_id == project_id, CheckProposal.signature_id == signature_id,
        CheckProposal.state == "proposed").limit(1))).scalar_one_or_none() is not None


async def ignore_finding(db: AsyncSession, project_id: str, event: CommentEvent, reason: str, user_id: str, who: str,
                         send: Any) -> str:
    from ..workflow_runs.corrections.sources import review_ignored

    run = await last_posted(db, project_id, event.repository, event.pr_id)
    facts = dict(dict(run.context or {}).get(CONTEXT_KEY) or {}) if run is not None else {}
    finding = next((item for item in facts.get("open_findings") or [] if event.inline
                    and str(item.get("comment_id") or "") == event.thread_root), None)
    if run is None or finding is None:
        await send({"comment": "Octryx: write `ignore` (after the mention) as a reply in the thread of one of its "
                               "findings."} if not event.inline else {"thread_answers": [{
                                   "comment_id": event.thread_root, "resolve": False,
                                   "reply": "Octryx: this thread carries no open finding of its last review."}]})
        return "no_finding"
    review = dict(dict(run.context or {}).get("review") or {})
    check = check_of(review, finding)
    ignored = [*(facts.get("ignored") or []), {**{key: finding.get(key) for key in (
        "id", "severity", "file", "line", "fix")}, "by": user_id, "reason": reason,
        **({"check": check} if check is not None else {})}]
    open_findings = [item for item in facts.get("open_findings") or [] if item.get("id") != finding.get("id")]
    posted = dict(facts.get("posted") or {})
    # Only this one: an id that was ignored on an earlier pass can be open again.
    blocking = [ident for ident in posted.get("blocking") or [] if ident != finding.get("id")]
    run.context = {**dict(run.context or {}), CONTEXT_KEY: {
        **facts, "open_findings": open_findings, "ignored": ignored, "posted": {**posted, "blocking": blocking}}}
    flag_modified(run, "context")
    signature = await review_ignored(db, run, finding, reason, who, user_id)
    proposed = signature is not None and await _proposed(db, project_id, signature.id)
    await db.commit()
    from .outcomes import count_ignored

    count_ignored(event.provider, event.repository, finding)  # F3
    because = f": {reason}" if reason else ""
    proposal = (" Proposed to the Workspace as a convention for agents and reviewers; another person approves it."
                if proposed else "")
    await send({"thread_answers": [{"comment_id": event.thread_root, "resolve": True,
                                    "reply": f"🙈 Ignored by {who}{because}.{proposal}"}]})
    if "blocking" in posted and posted.get("state") == "failure" and not blocking and not withheld_reason(review):
        await send({"commit_status": {"state": "success", "target_url": str(facts.get("url") or ""),
                                      "description": f"No blocking findings ({len(ignored)} ignored)"}},
                   commit=str(facts.get("reviewed_sha") or ""))
    return "ignored"


__all__ = ["NEAR_LINES", "ignore_finding", "last_posted", "standing_ignores", "without_ignored"]
