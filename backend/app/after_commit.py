"""Schedule each task once, in order, after its outermost transaction commits."""

from collections.abc import Callable

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

_PENDING = "after_commit_schedules"


def schedule_after_commit(db: AsyncSession, schedule: Callable[[str], None], key: str) -> None:
    session = db.sync_session
    bucket = session.info.setdefault(_PENDING, {}).setdefault(session.get_nested_transaction(), {})
    bucket[schedule, key] = None
    if not event.contains(session, "after_commit", _committed):
        event.listen(session, "after_commit", _committed)
        event.listen(session, "after_rollback", _discard)


def _committed(session: Session) -> None:
    pending = session.info.get(_PENDING)
    if not pending:
        return
    nested = session.get_nested_transaction()
    if nested is not None:
        parent = nested.parent
        bucket = pending.pop(nested, {})
        pending.setdefault(parent if parent and parent.nested else None, {}).update(bucket)
        return
    session.info.pop(_PENDING, None)
    for schedule, key in pending.get(None, {}):
        schedule(key)


def _discard(session: Session) -> None:
    nested = session.get_nested_transaction()
    if nested is None:
        session.info.pop(_PENDING, None)
    else:
        session.info.get(_PENDING, {}).pop(nested, None)


__all__ = ["schedule_after_commit"]
