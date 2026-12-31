"""octryx.pool.stalled: the problem alerts' sweep also emits once for each pool entry nobody took within the
stalled time; the outbox's dedupe key makes every later sweep of the same entry a no-op."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import exists, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project, Session, SessionHandover, TriggerEvent, WorkflowRun
from ...time_utils import utc_now
from .trigger_octryx import POOL_STALLED, SOURCE, workspace_level
from .trigger_outbox import emit_event

# An entry stalled longer ago than this was there before anyone could have bound a flow to it.
LOOKBACK_DAYS = 7
MAX_PER_SWEEP = 200


def _dedupe(handover_id: Any) -> Any:
    return literal("handover:") + handover_id + literal(":stalled")


async def sweep(db: AsyncSession, *, now=None) -> int:
    from app.services.workflow_run_contracts.lifecycle import ACTIVE_STATUSES

    from ..session.handover_pool import still_open
    from ..session_contracts.handover import STATUS_PENDING
    from ..workflow_runs.sources.octryx import STALLED_MINUTES

    stalled_before = (now or utc_now()) - timedelta(minutes=STALLED_MINUTES)
    # An entry whose run has ended is no longer waiting: left out here, so it never crowds out the newer ones.
    rows = (await db.execute(select(SessionHandover, Session).join(Session, Session.id == SessionHandover.session_id)
                             .outerjoin(WorkflowRun, WorkflowRun.id == SessionHandover.run_id)
                             .where(SessionHandover.status == STATUS_PENDING, SessionHandover.to_user_id.is_(None),
                                    or_(SessionHandover.run_id.is_(None), WorkflowRun.status.in_(ACTIVE_STATUSES)),
                                    Session.project_id.is_not(None),
                                    SessionHandover.created_at <= stalled_before,
                                    SessionHandover.created_at > stalled_before - timedelta(days=LOOKBACK_DAYS),
                                    ~exists().where(TriggerEvent.project_id == Session.project_id,
                                                    TriggerEvent.dedupe_key == _dedupe(SessionHandover.id)))
                             .order_by(SessionHandover.created_at).limit(MAX_PER_SWEEP))).all()
    emitted = 0
    for row, session in rows:
        run = await db.get(WorkflowRun, row.run_id) if row.run_id else None
        if not still_open(row, run):
            continue
        needs = dict(row.needs or {})
        title = (run.title if run is not None else "") or dict(session.metadata_ or {}).get("title") or "Session"
        emitted += bool(await emit_event(
            db, workspace_id=session.project_id, type=POOL_STALLED, source=SOURCE, subject_kind="handover",
            subject_id=row.id, dedupe_key=f"handover:{row.id}:stalled",
            occurred_at=row.created_at + timedelta(minutes=STALLED_MINUTES),
            classification=workspace_level(await db.get(Project, session.project_id)), caused_by_run=row.run_id,
            data={"id": row.id, "title": title, "kind": "handover", "status": "stalled",
                  "waiting_since": row.created_at.isoformat() if row.created_at else None,
                  "engine": needs.get("engine"), "profile": needs.get("profile"), "run_id": row.run_id,
                  "link": f"/chat?session_id={session.id}"}))
    return emitted


__all__ = ["LOOKBACK_DAYS", "MAX_PER_SWEEP", "sweep"]
