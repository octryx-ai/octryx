"""One attempt at a time per phased start, recorded with its proposal: what a retry may repeat and what it may not."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.compatibility.work import ticket_field

from ...db.core import ensure_savepoint_transaction
from ...models import Session as AgentSession
from ..runtime_ownership.process_identity import current_process_id
from ..runtime_ownership.process_lease import live_process_ids
from .phased_start import update_proposal
from .phased_start_messages import _retry_hint
from .proposal_decision import pending_workflow_proposal
from .ticket_start import settled as settled_ticket

ATTEMPT = "attempt"
STEP_PREPARE = "prepare"  # the issue and the Work item: their own records say what a retry skips
STEP_RUN = "run"  # the run's first steps commit on their own: an interruption here leaves its outcome unknown
STATE_NEEDS_CLARIFICATION = "needs_clarification"
RUN_START_UNCONFIRMED = "run_start_unconfirmed"
_INTERRUPTED = "The start was interrupted."
_RUN_UNCONFIRMED = ("The start was interrupted while the run was being created. Check the Work item's runs before "
                    "you start it again.")
REFUSAL_KEYS = ("error", "state", "reason")


def new_attempt(step: str = STEP_PREPARE) -> dict[str, str]:
    return {"process_id": current_process_id(), "step": step}


def interrupted(progress: dict[str, Any]) -> dict[str, Any]:
    settled = {key: value for key, value in progress.items() if key not in (ATTEMPT, *REFUSAL_KEYS)}
    field = ticket_field(settled)
    if settled.get(field):
        settled[field] = settled_ticket(settled[field])
    if settled.get("run_id"):
        return settled  # stored before the interruption
    if dict(progress.get(ATTEMPT) or {}).get("step") == STEP_RUN:
        return {**settled, "error": _RUN_UNCONFIRMED, "state": STATE_NEEDS_CLARIFICATION,
                "reason": RUN_START_UNCONFIRMED}
    return {**settled, "error": _retry_hint(_INTERRUPTED)}


async def _is_running(db: AsyncSession, attempt: dict[str, Any]) -> bool:
    owner = str(attempt.get("process_id") or "")
    return owner == current_process_id() or owner in await live_process_ids(db, [owner])


async def claim_retry(db: AsyncSession, *, session_id: str, proposal_id: str) -> dict[str, Any] | None:
    # The pending proposal, taken for one new attempt; None when there is nothing to retry or another attempt runs.
    # Every way out commits: it ends the lock and, unlike a rollback, keeps the caller's objects loaded.
    await db.commit()
    await ensure_savepoint_transaction(db)  # SQLite has no row lock: its write lock is taken before the read
    session = await db.get(AgentSession, session_id, with_for_update=True, populate_existing=True)
    pending = pending_workflow_proposal(session.metadata_ if session is not None else None)
    claimed = None
    if pending and pending.get("phased") and pending.get("proposal_id") == proposal_id:
        claimed = await _claimed(db, session, pending)
    await db.commit()
    return claimed


async def _claimed(db: AsyncSession, session: AgentSession, pending: dict[str, Any]) -> dict[str, Any] | None:
    started = pending.get("started")
    if not isinstance(started, dict) or not isinstance(pending.get("start"), dict):
        return None
    if isinstance(started.get(ATTEMPT), dict):
        if await _is_running(db, started[ATTEMPT]):
            return None
        started = interrupted(started)  # its process is gone
        update_proposal(session, started=started)
    if "error" not in started or started.get("reason") == RUN_START_UNCONFIRMED:
        return None
    progress = {key: value for key, value in started.items() if key not in REFUSAL_KEYS}
    return update_proposal(session, started={**progress, ATTEMPT: new_attempt()})


__all__ = ["ATTEMPT", "REFUSAL_KEYS", "STEP_RUN", "claim_retry", "interrupted", "new_attempt"]
