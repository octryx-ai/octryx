"""The PR review bot's agent checks step: run the Workspace's checks on the reviewed commit and post one status each."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkflowRun
from ..agent_checks.run import ref, run_checks, status
from ..agent_checks.store import active

Post = Callable[[dict[str, Any]], Awaitable[Any]]
NOT_RUN = "the checks could not run; an administrator finds the cause in the server log"
logger = logging.getLogger(__name__)


async def report_checks(db: AsyncSession, run: WorkflowRun, *, diff: str | None, post: Post,
                        model_factory: Any = None) -> list[dict[str, Any]]:
    from ...metrics.check_proposal_metrics import count_agent_check as count
    from ..prompt_catalog.out_of_turn import scoped_prompt_set
    from ..workflow_runs.review.call_inputs import check_model_for_run

    checks = await active(db, str(run.project_id or ""))
    if not checks:
        return []
    try:
        # The bot publishes outside any agent turn, so no prompt set is bound yet: bind the Workspace's own.
        async with scoped_prompt_set(db, workspace_id=str(run.project_id)):
            model = await check_model_for_run(db, run, model_factory)
            results = await run_checks(checks, repository=str(run.repository or ""), diff=diff, model=model)
    except Exception:  # noqa: BLE001 - every check still gets its status: an error, never a silent pending
        logger.warning("agent_checks.not_run run=%s", run.id, exc_info=True)
        results = [{"check": check, "verdict": "error", "evidence": [], "why": NOT_RUN} for check in checks]
    reported = []
    for result in results:
        check = result["check"]
        posted = await post(status(check, result))
        count(str(run.project_id), check.severity, result["verdict"])
        reported.append({"key": ref(check), "version": check.version, "severity": check.severity,
                         "verdict": result["verdict"], "evidence": result["evidence"], "why": result["why"],
                         "posted": bool(getattr(posted, "ok", False))})
    return reported


__all__ = ["NOT_RUN", "report_checks"]
