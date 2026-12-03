"""Delivery outcomes as dated facts (``observability.team_facts``): the run counts its review rounds, send-backs and
first check at event time; its end and its pull request's merge or revert add one increment each, exactly once."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkflowRun
from ...models.runtime.secure_work import WorkItem
from ...models.runtime.team_facts import OutcomeFactDaily
from ...time_utils import ensure_utc, utc_now

logger = logging.getLogger(__name__)

COUNTERS_KEY = "outcome_counters"
OUTCOME_KEY = "outcome"


def count_event(run: WorkflowRun, kind: str, detail: dict[str, Any]) -> None:
    from .pipeline import EVENT_REPORTED, STATE_GREEN, STATE_RED
    from .review.runner import EVENT_REVIEW
    from .review.verdict import VERDICT_CHANGES

    counters = dict(dict(run.context or {}).get(COUNTERS_KEY) or {})
    state = str(detail.get("state") or "")
    if kind == EVENT_REVIEW:
        counters["review_rounds"] = int(counters.get("review_rounds") or 0) + 1
        if detail.get("verdict") == VERDICT_CHANGES:
            counters["send_backs"] = int(counters.get("send_backs") or 0) + 1
    # A skipped step or the platform's own environment gap says nothing about the agent's work.
    elif kind == EVENT_REPORTED and state in (STATE_GREEN, STATE_RED) and not detail.get("environment"):
        counters.setdefault("first_check", state)
        if state == STATE_RED:
            counters["send_backs"] = int(counters.get("send_backs") or 0) + 1
    else:
        return
    run.context = {**dict(run.context or {}), COUNTERS_KEY: counters}


def _marked(run: WorkflowRun, mark: str) -> bool:
    return bool(dict(dict(run.context or {}).get(OUTCOME_KEY) or {}).get(mark))


def _mark(run: WorkflowRun, **values: Any) -> None:
    outcome = dict(dict(run.context or {}).get(OUTCOME_KEY) or {})
    run.context = {**dict(run.context or {}), OUTCOME_KEY: {**outcome, **values}}


async def _key(db: AsyncSession, run: WorkflowRun) -> dict[str, str]:
    item = await db.get(WorkItem, run.work_item_id) if run.work_item_id else None
    return {"epic_key": str(getattr(item, "epic_key", None) or ""), "repository": str(run.repository or "")}


async def _add(db: AsyncSession, run: WorkflowRun, day: date, key: dict[str, str], **increments: Any) -> None:
    from ..observability.team_facts import add_facts

    await add_facts(db, OutcomeFactDaily, workspace_id=run.project_id, day=day, key=key, **increments)


async def _isolated(db: AsyncSession, run: WorkflowRun,
                    step: Callable[[AsyncSession, WorkflowRun], Awaitable[bool]]) -> bool:
    # A fact is never worth the run's own move: a failure rolls back only the fact and its claim.
    from .records import _CLAIMS

    claims = db.info.setdefault(_CLAIMS, {})
    held = claims.get(run.id)
    try:
        async with db.begin_nested():
            return await step(db, run)
    except Exception:  # noqa: BLE001
        logger.warning("outcome_fact_failed run=%s step=%s", run.id, step.__name__, exc_info=True)
        if held is None:
            claims.pop(run.id, None)
        else:
            claims[run.id] = held
        await db.refresh(run)
        return False


async def _first_check(db: AsyncSession, run: WorkflowRun) -> bool:
    from .pipeline import STATE_GREEN
    from .records import reclaim_run

    first = dict(dict(run.context or {}).get(COUNTERS_KEY) or {}).get("first_check")
    if not run.project_id or not first or _marked(run, "first_check_counted") or not await reclaim_run(db, run):
        return False
    _mark(run, first_check_counted=True)
    await _add(db, run, utc_now().date(), await _key(db, run), checks_first_reports=1,
               checks_first_green=1 if first == STATE_GREEN else 0)
    return True


async def on_run_end(db: AsyncSession, run: WorkflowRun) -> None:
    await _isolated(db, run, _first_check)


def _rounds_bucket(rounds: int) -> dict[str, int]:
    if rounds <= 0:
        return {}
    return {f"merged_after_rounds_{rounds}" if rounds <= 3 else "merged_after_rounds_4plus": 1}


async def on_merged(db: AsyncSession, run: WorkflowRun) -> bool:
    from .octryx.model_guard import run_costs
    from .records import lock_run

    if not run.project_id or _marked(run, "merged_day"):
        return False
    run = await lock_run(db, run)  # a second delivery of the same merge finds the mark and adds nothing
    if _marked(run, "merged_day"):
        return False
    now = utc_now()
    counters = dict(dict(run.context or {}).get(COUNTERS_KEY) or {})
    rounds = int(counters.get("review_rounds") or 0)
    item = await db.get(WorkItem, run.work_item_id) if run.work_item_id else None
    started = getattr(item, "created_at", None) or run.created_at
    lead = int((ensure_utc(now) - ensure_utc(started)).total_seconds()) if started else 0
    api, seat = await run_costs(db, run)
    key = await _key(db, run)
    _mark(run, merged_day=now.date().isoformat(), **key)
    await _add(db, run, now.date(), key, merged=1, review_rounds_sum=rounds, lead_seconds_sum=max(0, lead),
               first_pass_merged=0 if int(counters.get("send_backs") or 0) else 1, **_rounds_bucket(rounds),
               cost_api_usd_sum=Decimal(str(round(api, 4))), cost_seat_equivalent_usd_sum=Decimal(str(round(seat, 4))))
    return True


async def on_reverted(db: AsyncSession, run: WorkflowRun) -> bool:
    from .records import lock_run

    if not run.project_id or not _marked(run, "merged_day") or _marked(run, "reverted"):
        return False
    run = await lock_run(db, run)
    outcome = dict(dict(run.context or {}).get(OUTCOME_KEY) or {})
    if not outcome.get("merged_day") or outcome.get("reverted"):
        return False
    _mark(run, reverted=True)
    await _add(db, run, date.fromisoformat(outcome["merged_day"]),
               {"epic_key": str(outcome.get("epic_key") or ""), "repository": str(outcome.get("repository") or "")},
               reverted=1)
    return True


async def pull_request_facts(db: AsyncSession, event: Any, *, project_id: str | None) -> None:
    from ..secure_work.pull_requests.record_identity import same_pull_request, stored_identity
    from .watch import REVERT_LOOKBACK_DAYS, event_pull_request
    from .watch_events import PR_MERGED

    name = str(event.repository or "").strip().strip("/").rsplit("/", 1)[-1].lower()
    if event.condition != PR_MERGED or not project_id or not name:
        return
    merged = event_pull_request(event)
    reverted = event_pull_request(event, event.reverts) if event.reverts else None
    # Only runs whose repository names the event's: a superset, since the stored form's case and prefix vary, and the
    # identity match below decides; a merge missed here would never be counted.
    runs = (await db.execute(select(WorkflowRun).where(
        WorkflowRun.project_id == project_id, func.lower(WorkflowRun.repository).contains(name, autoescape=True),
        WorkflowRun.created_at >= utc_now() - timedelta(days=REVERT_LOOKBACK_DAYS))
        .order_by(WorkflowRun.created_at.desc()))).scalars().all()
    # A later run of the same Work item adopts the pull request: one pull request is one merge, counted on the newest.
    sharing = [run for run in runs if same_pull_request(merged, stored_identity(run.pull_request))]
    if sharing and not any(_marked(run, "merged_day") for run in sharing):
        await _isolated(db, sharing[0], on_merged)
    if reverted is not None:
        counted = next((run for run in runs if _marked(run, "merged_day")
                        and same_pull_request(reverted, stored_identity(run.pull_request))), None)
        if counted is not None:
            await _isolated(db, counted, on_reverted)


__all__ = ["COUNTERS_KEY", "OUTCOME_KEY", "count_event", "on_merged", "on_reverted", "on_run_end",
           "pull_request_facts"]
