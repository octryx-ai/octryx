"""A run asks for a seat once and resolves outstanding requests on takeover."""

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import SessionHandover, WorkflowRun
from ...time_utils import utc_now
from ..session_contracts.handover import STATUS_ACCEPTED, STATUS_PENDING

SOURCE_SEAT = "seat_required"


async def open_seat_entry(db: AsyncSession, run: WorkflowRun, needs: dict[str, str]) -> None:
    from app.services.workflow_run_contracts.session_runs import main_session_id

    session_id = await main_session_id(db, run)
    if not session_id or (await db.execute(select(SessionHandover.id).where(
            SessionHandover.run_id == run.id, SessionHandover.status == STATUS_PENDING))).first() is not None:
        return
    db.add(SessionHandover(session_id=session_id, run_id=run.id, from_user_id=str(run.requested_by),
                           source=SOURCE_SEAT, needs=needs, status=STATUS_PENDING,
                           reason="The run needs a seat that only a person's device holds."))


async def close_run_entries(db: AsyncSession, run: WorkflowRun, *, user_id: str) -> None:
    await db.execute(update(SessionHandover).where(SessionHandover.run_id == run.id,
                                                   SessionHandover.status == STATUS_PENDING)
                     .values(status=STATUS_ACCEPTED, to_user_id=user_id, resolved_at=utc_now()))
