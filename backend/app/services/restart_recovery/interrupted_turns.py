"""One rule for turns without a live owner, applied at startup and by the sweeper."""

from __future__ import annotations

import logging
from collections import Counter

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AgentChainRun, AuditLog, Session
from ..product_run.interruption import SettledAttempt, settle_orphaned_attempts
from ..runtime_ownership.process_lease import prune_expired_process_leases
from ..runtime_ownership.settlement import TRIGGER_STARTUP, TRIGGER_SWEEP, InterruptionSettlement
from ..runtime_ownership.task_runs import settle_orphaned_task_runs
from ..session.chain_interruption import interrupt_orphaned_chains
from ..session.turn_interruption import INTERRUPTED_BY_RESTART, settle_orphaned_running_sessions
from ..workflow_runs.restart_interruption import pause_runs_of_interrupted_sessions

logger = logging.getLogger(__name__)

TRIGGERS = frozenset({TRIGGER_STARTUP, TRIGGER_SWEEP})
AUDIT_ACTION = "runtime.turn_interrupted"


async def settle_interrupted_turns(db: AsyncSession, *, trigger: str) -> InterruptionSettlement:
    if trigger not in TRIGGERS:
        raise ValueError("unknown interruption trigger")
    sessions = await settle_orphaned_running_sessions(db)
    attempts = await settle_orphaned_attempts(db)
    # A workflow run whose Server turn was among them pauses instead of staying ``running`` with nobody driving it.
    paused_runs = await pause_runs_of_interrupted_sessions(db, sessions)
    task_runs = await settle_orphaned_task_runs(db)

    chains = await interrupt_orphaned_chains(db, trigger=trigger)
    stopping = select(AgentChainRun).where(AgentChainRun.status == "stopping").with_for_update(skip_locked=True)
    for chain in await db.scalars(stopping):
        await chain.settle_if_stopped(db)

    _record_interruptions(db, sessions, attempts, trigger=trigger)
    pruned = await prune_expired_process_leases(db)
    await db.flush()
    result = InterruptionSettlement(sessions=len(sessions), attempts=len(attempts), pruned_leases=pruned,
                                    paused_runs=len(paused_runs), task_runs=len(task_runs), chains=len(chains))
    if result.sessions or result.attempts or result.task_runs or result.chains:
        logger.warning(
            "interrupted_turns_settled",
            extra={"trigger": trigger, "sessions": result.sessions, "attempts": result.attempts,
                   "paused_runs": result.paused_runs, "task_runs": result.task_runs,
                   "chains": result.chains},
        )
    return result


def _record_interruptions(db: AsyncSession, sessions: list[Session], attempts: list[SettledAttempt], *,
                          trigger: str) -> None:
    owners: dict[str, str] = {session.id: session.user_id for session in sessions}
    attempt_counts: Counter[str] = Counter()
    for attempt in attempts:
        owners.setdefault(attempt.session_id, attempt.owner_user_id)
        attempt_counts[attempt.session_id] += 1
    settled_session_ids = {session.id for session in sessions}
    for session_id, user_id in owners.items():
        db.add(
            AuditLog(
                user_id=user_id,
                session_id=session_id,
                action=AUDIT_ACTION,
                resource_type="session",
                resource_id=session_id,
                details={
                    "reason": INTERRUPTED_BY_RESTART,
                    "trigger": trigger,
                    "session_settled": int(session_id in settled_session_ids),
                    "attempts_settled": attempt_counts[session_id],
                },
            )
        )


__all__ = ["AUDIT_ACTION", "settle_interrupted_turns"]
