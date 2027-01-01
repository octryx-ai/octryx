"""A run that waits for an external state: the server observes it, never the agent."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkflowRun
from ...time_utils import utc_now
from .graph import graph_for_run
from .pause import payload_hash
from .platform.availability import condition_rules
from .records import WorkflowRunError, lock_run, record_event
from .states import STATUS_WAITING, WAITING_CONFIRMATION, WAITING_WATCH
from .watch_events import (
    CI_FAILED,
    CI_SUCCEEDED,
    PR_APPROVED,
    PR_DECLINED,
    PR_MERGED,
    WatchEvent,
)
from .watch_matching import (
    ci_params,
    current_target,
    event_pull_request,
    matches,
    watch_snapshot,
    watch_target,
)
from .watch_provider import ci_access_reasons, watch_providers
from .worker import WorkflowWorker

logger = logging.getLogger(__name__)

ADVANCE_AUTO = "auto"
CI_ABSENT = "ci.absent"
EVENT_WATCH_MET = "watch_condition_met"
POLL_INTERVAL_SECONDS = 300


async def _watching_runs(db: AsyncSession, *, project_id: str | None = None) -> list[WorkflowRun]:
    query = select(WorkflowRun).where(WorkflowRun.status == STATUS_WAITING, WorkflowRun.waiting_kind == WAITING_WATCH)
    if project_id is not None:
        query = query.where(WorkflowRun.project_id == project_id)
    return list((await db.execute(query)).scalars().all())


async def _claimed(db: AsyncSession, run: WorkflowRun) -> WorkflowRun | None:
    try:
        run = await lock_run(db, run)
    except WorkflowRunError:
        return None
    return run if run.status == STATUS_WAITING and run.waiting_kind == WAITING_WATCH else None


async def record_condition(db: AsyncSession, run: WorkflowRun, condition: str, *, source: str,
                           detail: dict[str, Any] | None = None) -> bool:
    from .engine import resolve_current_node

    if run.status != STATUS_WAITING or run.waiting_kind != WAITING_WATCH:
        return False
    node = (await graph_for_run(db, run)).nodes.get(run.current_node_id or "")
    if node is None or condition not in {str(item) for item in node.config.get("conditions") or []}:
        return False
    if condition in (CI_SUCCEEDED, CI_FAILED, CI_ABSENT):
        if ((run.node_state or {}).get("waiting") or {}).get("reason") in ci_access_reasons():
            return False
    met = {"condition": condition, "source": source, "detail": dict(detail or {}), "at": utc_now().isoformat()}
    context = dict(run.context or {})
    context["watched"] = {**dict(context.get("watched") or {}), node.id: met}
    run.context = context
    record_event(db, run, EVENT_WATCH_MET, node_id=node.id, detail={"condition": condition, "source": source})
    if condition in (PR_MERGED, PR_DECLINED):  # the recorded PR is re-read from its host by the refresh worker
        from ..secure_work.pull_requests.refresh import request_refresh_for_run

        await request_refresh_for_run(db, run)
    if str(node.config.get("advance") or "") == ADVANCE_AUTO:
        await resolve_current_node(db, run, condition, actor_id=None)
        return True
    payload = {"subject": "advance", "watched": condition, "ticket_key": run.ticket_key, "branch": run.branch,
               "pull_request": dict(run.pull_request or {})}
    state = dict(run.node_state or {})
    run.waiting_kind = WAITING_CONFIRMATION
    run.node_state = {**state, "waiting": {**dict(state.get("waiting") or {}), "kind": WAITING_CONFIRMATION,
                                           "subject": "advance", "watched": condition, "payload": payload,
                                           "payload_hash": payload_hash(payload), "since": utc_now().isoformat(),
                                           "question": f"Observed: {condition}. Go on?"}}
    return True


async def deliver_event(
    db: AsyncSession, event: WatchEvent, *, source: str, project_id: str | None = None
) -> list[str]:
    # A webhook's event reaches only the runs of the webhook's Workspace.
    if event.condition == PR_MERGED and event.repository:
        # A merge refreshes the repository's code graph (mirror, index), whether a run waits or not.
        from ..code_intelligence.graph_refresh import on_pr_merged

        try:
            await on_pr_merged(db, event.repository, project_id)
        except Exception:  # noqa: BLE001 - the code graph never stops a run's watch
            logger.exception("code_graph.pr_merged_refresh_not_started")
    if event.condition == PR_MERGED and event.reverts:
        await record_revert(db, event, project_id=project_id)
    moved = []
    for run in await _watching_runs(db, project_id=project_id):
        if not matches(event, current_target(run)):
            continue
        observed = watch_snapshot(run)
        run = await _claimed(db, run)
        if run is None or observed != watch_snapshot(run):
            continue
        if await record_condition(db, run, event.condition, source=source, detail=event.to_dict()):
            moved.append(run.id)
    return moved


EVENT_PR_REVERTED = "pr_reverted"
REVERT_LOOKBACK_DAYS = 90


async def record_revert(db: AsyncSession, event: WatchEvent, *, project_id: str | None = None) -> list[str]:
    from datetime import timedelta

    from ..secure_work.pull_requests.record_identity import same_pull_request, stored_identity
    from .corrections.sources import revert as revert_correction

    query = select(WorkflowRun).where(WorkflowRun.created_at >= utc_now() - timedelta(days=REVERT_LOOKBACK_DAYS))
    query = query.where(WorkflowRun.project_id == project_id) if project_id else query
    reverted, reverted_pr = [], event_pull_request(event, event.reverts)
    for run in (await db.execute(query)).scalars():
        if same_pull_request(reverted_pr, stored_identity(run.pull_request)):
            record_event(db, run, EVENT_PR_REVERTED, node_id=None,
                         detail={"provider": event.provider, "repository": event.repository,
                                 "reverted_pr": event.reverts, "revert_pr": event.pr_id})
            await revert_correction(db, run, reverted_pr=event.reverts, revert_pr=event.pr_id)
            reverted.append(run.id)
    return reverted


def pr_condition(provider: str, result: dict[str, Any]) -> str | None:
    state = str(result.get("state") or "").lower()
    if result.get("merged") is True or state == "merged":
        return PR_MERGED
    if state in ("closed", "declined"):
        return PR_DECLINED
    source = watch_providers().get(provider)
    return PR_APPROVED if source is not None and source.approved(result) else None


async def _poll_run(db: AsyncSession, run: WorkflowRun) -> tuple[str | None, Any]:
    from ..secure_work.pull_requests.record_identity import stored_identity
    from .platform import ci
    from .platform.pr_adoption import read_recorded_pull_request

    node = (await graph_for_run(db, run)).nodes.get(run.current_node_id or "")
    conditions = {str(item) for item in (node.config.get("conditions") if node else None) or []}
    identity = stored_identity(run.pull_request)
    if conditions & {PR_APPROVED, PR_MERGED, PR_DECLINED} and identity is not None:
        outcome = await read_recorded_pull_request(db, run, identity)
        condition = pr_condition(identity["provider"], outcome.result) if outcome is not None and outcome.ok else None
        if condition in conditions:
            return condition, None
    if conditions & {CI_SUCCEEDED, CI_FAILED, CI_ABSENT}:
        result = await ci.read_ci_status(db, run, ci_params(run, dict(node.config.get("params") or {})) if node else {})
        condition = {"succeeded": CI_SUCCEEDED, "failed": CI_FAILED}.get(result.state)
        if CI_ABSENT in conditions and result.no_build and _grace_elapsed(run):
            return CI_ABSENT, result
        return (condition if condition in conditions else None), result
    for condition in sorted(conditions):
        rules = condition_rules(condition)
        if rules is not None and await rules.observed(db, run, condition, dict(node.config.get("params") or {})):
            return condition, None
    return None, None


NO_CI_GRACE_MINUTES = 10


def _grace_elapsed(run: WorkflowRun) -> bool:
    from datetime import datetime, timedelta

    from ...time_utils import ensure_utc, utc_now_aware

    try:
        entered = datetime.fromisoformat(str((run.node_state or {}).get("entered_at") or ""))
    except ValueError:
        return False
    return utc_now_aware() - ensure_utc(entered) >= timedelta(minutes=NO_CI_GRACE_MINUTES)


def _show_ci_access(run: WorkflowRun, provider: str, unreadable: bool) -> None:
    source = watch_providers().get(provider)
    if source is None or not source.ci_access_reason:
        return
    state = dict(run.node_state or {})
    waiting = dict(state.get("waiting") or {})
    if unreadable:
        waiting["reason"] = source.ci_access_reason
    elif waiting.get("reason") == source.ci_access_reason:
        waiting.pop("reason")
    else:
        return
    run.node_state = {**state, "waiting": waiting}


async def poll_watching_runs(db: AsyncSession) -> int:
    # Reads happen without the run claim and each run commits on its own, so no row stays locked across network calls.
    from .platform.ci import record_ci

    moved = 0
    for run_id in [run.id for run in await _watching_runs(db)]:
        run = await db.get(WorkflowRun, run_id)
        if run is None or run.status != STATUS_WAITING or run.waiting_kind != WAITING_WATCH:
            continue
        observed = watch_snapshot(run)
        try:
            condition, ci_result = await _poll_run(db, run)
        except Exception:
            logger.warning("workflow_run.watch_poll_failed run_id=%s", run_id, exc_info=True)
            await db.rollback()
            continue
        if condition or ci_result is not None:
            run = await _claimed(db, run)
            if run is None or observed != watch_snapshot(run):
                await db.commit()
                continue
            if ci_result is not None:
                record_ci(run, ci_result)
                if ci_result.access_error is not None:
                    _show_ci_access(run, ci_result.provider, ci_result.access_error)
            if condition and await record_condition(db, run, condition, source="poll"):
                moved += 1
        await db.commit()
    return moved


class WatchPollWorker(WorkflowWorker):
    def __init__(self, session_factory, *, interval_seconds: int = POLL_INTERVAL_SECONDS) -> None:
        super().__init__(session_factory, interval_seconds=interval_seconds)

    async def _run_loop(self) -> None:
        while True:
            await asyncio.sleep(self._interval_seconds)
            try:
                async with self._session_factory() as db:
                    await poll_watching_runs(db)
            except Exception:
                logger.exception("Workflow run watch poll failed")


__all__ = ["ADVANCE_AUTO", "WatchPollWorker", "deliver_event", "event_pull_request", "matches", "pr_condition",
           "poll_watching_runs", "record_condition", "watch_target"]
