"""``scm.comment``: post a run text (a review verdict and its findings, ...) on the run's pull request."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from ...repository_identity import RepoRef, parse_repository
from .dispatch import FAILED, ToolOutcome, dispatch_tool
from .external_writes import send_once, with_reference
from .repo_ref import repository_refusal
from .scm_provider import scm_provider
from .scm_writes import Read, comment_lookup, comment_slot, pin_pull_request
from .texts import run_text


def _reader(db: AsyncSession, run: WorkflowRun, ref: RepoRef, tool: str) -> Read:
    async def read(extra: dict[str, Any]) -> ToolOutcome:
        return await dispatch_tool(db, run, tool, {**ref.args(), **extra}, capability_class="read_only")

    return read


async def comment(db: AsyncSession, run: WorkflowRun, params: dict[str, Any]) -> ToolOutcome:
    ref = parse_repository(run.repository)
    if refused := repository_refusal(run, ref):
        return refused
    tools = getattr(scm_provider(ref.provider), "COMMENT_TOOLS", None)
    if tools is None:
        return ToolOutcome(FAILED, reason=f"a pull request comment is not available for {ref.provider} yet")
    body = await run_text(db, run, str(params.get("text_from") or "findings"))
    if not body:
        return ToolOutcome(FAILED, reason="nothing to comment")
    read = _reader(db, run, ref, tools["read"])
    pr_id = await pin_pull_request(run, ref, read)
    if isinstance(pr_id, ToolOutcome):
        return pr_id

    async def send(reference: str) -> ToolOutcome:
        return await dispatch_tool(db, run, tools["write"],
                                   {**ref.args(), "pr_id": pr_id, "text": with_reference(body, reference)},
                                   capability_class="deliver")

    return await send_once(db, run, slot=comment_slot(run, ref, pr_id), send=send,
                           lookup=comment_lookup(read, pr_id), receipt_key="comment_id",
                           content=body)


__all__ = ["comment"]
