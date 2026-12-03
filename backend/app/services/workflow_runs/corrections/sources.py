"""The sources of corrections, each called where its event happens (contract: Settings, ``sources``)."""

from __future__ import annotations

from typing import Any

from ....models import WorkflowRun
from .store import SESSION_LINK, WORKSPACE_WIDE, Correction, capture

MAX_SESSION_REFUSALS = 50


async def _for_run(db: Any, run: WorkflowRun, correction: Correction) -> Any:
    from ..run_memory.store import app_of

    kept = Correction(**{**correction.__dict__, "run_id": run.id,
                         "work_item_key": str(getattr(run, "ticket_key", "") or "")})
    return await capture(db, getattr(run, "project_id", None), getattr(run, "repository", None), app_of(run), kept)


async def review_fixed(db: Any, run: WorkflowRun, record: dict[str, Any], **code: str) -> None:
    """``code``: ``before_tree`` / ``after_tree`` (the platform's review) or ``before_sha`` / ``after_sha`` (the PR
    review bot's incremental pass)."""
    for item in record.get("dropped") or []:
        if isinstance(item, dict) and item.get("dropped") == "fixed":
            file = str(item.get("file") or "")
            await _for_run(db, run, Correction("review_fixed", "review", str(item.get("fix") or ""), file=file,
                                               code={**code, "paths": [_bare(file)] if _bare(file) else []}))


async def change_request(db: Any, run: WorkflowRun, reason: str, user: Any, subject: str) -> None:
    await _for_run(db, run, Correction("review_change_request", "change_request", reason,
                                       people=(user,) if user is not None else (), by=_ids(user)))


async def pipeline_red(db: Any, run: WorkflowRun, *, style_errors: list[str], failed: list[str],
                       missing_proofs: list[str], base_errors: list[str], tree: str = "") -> None:
    """``tree``: the tree the red pipeline ran on (``pipeline_head.binding``), the code with the mistake."""
    for kind, messages in (("code_style", style_errors), ("test", failed), ("proof", missing_proofs),
                           ("red_on_base", base_errors)):
        for message in messages:
            path = _first_path(str(message))
            await _for_run(db, run, Correction("pipeline_cause", kind, str(message), file=path,
                                               code={"before_tree": tree, "paths": [path] if path else []}))


async def refused_call(db: Any, run: WorkflowRun, reason: str, refused: str, worked: str) -> None:
    await _for_run(db, run, Correction("refused_call", "refused_call", f"{reason}: {refused}",
                                       file=_first_path(refused)))


async def revert(db: Any, run: WorkflowRun, *, reverted_pr: str, revert_pr: str) -> None:
    await _for_run(db, run, Correction("revert", "revert",
                                       f"Observed: pull request {reverted_pr} of this run was reverted by {revert_pr}",
                                       ref=f"revert/{reverted_pr}/{revert_pr}"))


async def review_ignored(db: Any, run: WorkflowRun, finding: dict[str, Any], reason: str, user: Any,
                         user_id: str = "") -> Any:
    """``@octryx ignore``: a person said this finding is no mistake here, a lesson for agents and reviewers alike.
    Returns the signature, or ``None`` when nothing was kept."""
    because, fix = " ".join(str(reason or "").split()), " ".join(str(finding.get("fix") or "").split())
    text = (f"Observed: reviewers do not report \"{fix}\" in {finding.get('file') or 'this repository'}"
            + (f" (reason: {because})" if because else ""))
    return await _for_run(db, run, Correction(
        "review_ignored", "review_ignored", text, file=str(finding.get("file") or ""),
        people=(user,) if user is not None else (), by=(user_id,) if user_id else (),
        ref=f"ignored/{finding.get('id') or ''}/{run.id}"))


async def pr_comment(db: Any, project_id: str, event: Any) -> None:
    """A person's comment on a pull request of a connected repository, by a linked Workspace member and not one of the
    bot's own posts."""
    import re

    from ...access_control import get_project_role_for_user
    from ...pr_review_bot.commands import parse_command
    from ...pr_review_bot.seat_choice import linked_users
    from .signature import data

    rules = data()["pr_comment"]
    body = str(getattr(event, "body", "") or "").strip()
    if len(body) < int(rules["min_chars"]) or parse_command(body) is not None or any(
            re.match(pattern, body) for pattern in rules["bot_bodies"]):
        return
    people = [user for user in await linked_users(db, event.repository, event.author, getattr(event, "author_id", ""))
              if user.account_type == "human" and await get_project_role_for_user(db, user.id, project_id)]
    if not people:
        return
    await capture(db, project_id, event.repository, ".", Correction(
        "pr_comment", "pr_comment", body, people=(event.author, *people), by=tuple(str(user.id) for user in people),
        ref=f"{event.repository}#{event.pr_id}/{event.comment_id}"))


def _ids(user: Any) -> tuple[str, ...]:
    ident = getattr(user, "id", None)
    return (str(ident),) if ident else ()


async def session_refusals(db: Any, project_id: str, session_id: str) -> None:
    """At a session's end, the kinds of tool call the Workspace policy refused in it (tool and reason, never the
    person's command). Workspace-wide, since a session has no repository; each kind counts once per session."""
    from sqlalchemy import select

    from ....models import ToolCall
    from ...agent_gateway.contract import TOOL_CALL_STATUS_DENIED

    rows = (await db.execute(select(ToolCall).where(
        ToolCall.session_id == session_id, ToolCall.status == TOOL_CALL_STATUS_DENIED,
    ).order_by(ToolCall.created_at).limit(MAX_SESSION_REFUSALS))).scalars().all()
    for row in rows:
        said = row.parameters if isinstance(row.parameters, dict) else {}
        reason = str(said.get("reason") or "refused")
        await capture(db, project_id, WORKSPACE_WIDE, ".", Correction(
            "session_refused_call", "refused_call",
            f"Observed: the Workspace policy refuses {row.tool_name} calls ({reason})",
            link=SESSION_LINK.format(session_id=session_id), ref=f"denied/{session_id}/{row.tool_name}/{reason}"))


def _bare(file: str) -> str:
    return file.split(":", 1)[0].strip().lstrip("./") if file and not file.startswith("(") else ""


def _first_path(text: str) -> str:
    import re

    found = re.search(r"(?:[\w.\-]+/)+[\w.\-]+\.\w+", text)
    return found.group(0) if found else ""


__all__ = ["change_request", "pipeline_red", "pr_comment", "refused_call", "revert", "review_fixed", "review_ignored",
           "session_refusals"]
