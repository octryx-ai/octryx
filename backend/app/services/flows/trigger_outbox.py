"""Writing trigger events: into the outbox in the producer's transaction (an event exists only if its change commits),
duplicates dropped by (Workspace, dedupe key) without failing the producer, and the dispatcher woken after commit."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from datetime import datetime
from typing import Any

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from ...models.runtime.trigger import TriggerEvent
from ...time_utils import utc_now

MAX_DATA_BYTES = 16_000
BULK_THRESHOLD = 50
ITEM_FIELDS = ("id", "work_item_id", "title", "kind", "status", "lane", "assignee", "customer", "organization",
               "created_at", "updated_at", "link", "previous")
_PENDING = "trigger_events_pending"
_WAKE = "trigger_events_wake"
_CAUSE = "trigger_events_caused_by_run"
_WRITTEN = "trigger_events_written"
# (run, session) whose step or tool call is changing things now.
_current_cause: ContextVar[tuple[str | None, str | None]] = ContextVar("trigger_cause", default=(None, None))
RowCollect = Callable[[Session, Any, bool], list[dict[str, Any]]]
FlushCollect = Callable[[Session], list[dict[str, Any]]]
_ROW_COLLECTORS: dict[type, list[RowCollect]] = {}
_FLUSH_COLLECTORS: list[FlushCollect] = []
_WAKERS: list[Callable[[], None]] = []


def session_cause(session: Session) -> str | None:
    return (session.info.get(_CAUSE) or (None, None))[0]


@contextmanager
def running(run_id: str | None, db: AsyncSession | None = None, *, session_id: str | None = None) -> Iterator[None]:
    # What a run's step or a chat session's tool call changes carries them as its cause, so the dispatcher can tell a
    # flow's own changes from others'. The database session keeps it until its commit: a flush may follow the step.
    token = _current_cause.set((run_id, session_id))
    if db is not None and (run_id or session_id):
        db.sync_session.info[_CAUSE] = (run_id, session_id)
    try:
        yield
    finally:
        _current_cause.reset(token)


def current_run() -> str | None:
    return _current_cause.get()[0]


@asynccontextmanager
async def tool_call_cause(context: Any) -> AsyncIterator[None]:
    # A tool called from a chat session (a device phase's engine) acts for the run that session belongs to.
    db, session_id = getattr(context, "db", None), getattr(context, "session_id", None)
    if not isinstance(db, AsyncSession) or not session_id or current_run():
        yield
        return
    from ..workflow_runs.run_sessions import run_for_session

    run = await run_for_session(db, session_id)
    with running(run.id if run else None, db, session_id=session_id):
        yield


def _bounded(data: Any) -> dict[str, Any]:
    data = {key: value for key, value in dict(data or {}).items() if key != "raw"}
    text = json.dumps(data, default=str)
    if len(text) <= MAX_DATA_BYTES:
        return json.loads(text)
    kept = {key: (value[:500] if isinstance(value, str) else value) for key, value in data.items()
            if key in ITEM_FIELDS}
    return {**json.loads(json.dumps(kept, default=str)), "truncated": True}


def event_row(*, workspace_id: str, type: str, dedupe_key: str, source: str = "", subject_kind: str = "",
              subject_id: str = "", data: Any = None, occurred_at: datetime | None = None, external: bool = False,
              verified: str | None = None, classification: str | None = None,
              caused_by_run: str | None = None, caused_by_session: str | None = None,
              bulk: bool = False, audience: str | None = None) -> dict[str, Any]:
    return {"id": str(uuid.uuid4()), "project_id": str(workspace_id), "type": str(type)[:160],
            "source": str(source or "")[:200], "occurred_at": occurred_at or utc_now(),
            "subject_kind": str(subject_kind or "")[:60], "subject_id": str(subject_id or "")[:200],
            "dedupe_key": str(dedupe_key)[:400], "data": _bounded(data), "external": bool(external),
            "verified": verified, "classification": classification,
            "caused_by_run": caused_by_run or current_run(),
            "caused_by_session": caused_by_session or _current_cause.get()[1], "bulk": bool(bulk),
            "audience": audience, "created_at": utc_now()}


def _insert(dialect: str, rows: list[dict[str, Any]]) -> Any:
    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    return insert(TriggerEvent.__table__).values(rows).on_conflict_do_nothing(
        index_elements=["project_id", "dedupe_key"])


async def emit_event(db: AsyncSession, **event_fields: Any) -> str | None:
    # The new event's id, or None when the same change was already emitted (a replay is a no-op).
    run_id, session_id = db.sync_session.info.get(_CAUSE) or (None, None)
    row = event_row(**{"caused_by_run": run_id, "caused_by_session": session_id, **event_fields})
    dialect = db.get_bind().dialect.name
    inserted = (await db.execute(_insert(dialect, [row]).returning(TriggerEvent.id))).scalar_one_or_none()
    if inserted is not None:
        db.sync_session.info[_WAKE] = True
    return inserted


def register_row_events(model: type, collect: RowCollect) -> None:
    _ROW_COLLECTORS.setdefault(model, []).append(collect)


def registered_row_events(model: type) -> list[RowCollect]:
    return list(_ROW_COLLECTORS.get(model, ()))


def register_flush_events(collect: FlushCollect) -> None:
    _FLUSH_COLLECTORS.append(collect)


def unregister_row_events(model: type, collect: RowCollect) -> None:
    if collect in _ROW_COLLECTORS.get(model, []):
        _ROW_COLLECTORS[model].remove(collect)


def on_commit(waker: Callable[[], None]) -> None:
    if waker not in _WAKERS:
        _WAKERS.append(waker)


@event.listens_for(Session, "before_flush")
def _collect_rows(session: Session, _context: Any, _instances: Any) -> None:
    if not _ROW_COLLECTORS:
        return
    pending = session.info.setdefault(_PENDING, [])
    for row in list(session.new):
        for collect in _ROW_COLLECTORS.get(type(row), ()):
            pending.extend(collect(session, row, True))
    for row in list(session.dirty):
        if session.is_modified(row):
            for collect in _ROW_COLLECTORS.get(type(row), ()):
                pending.extend(collect(session, row, False))


@event.listens_for(Session, "after_flush")
def _write_pending(session: Session, _context: Any) -> None:
    events = session.info.pop(_PENDING, [])
    for collect in _FLUSH_COLLECTORS:
        events.extend(collect(session))
    if not events:
        return
    run_id, session_id = session.info.get(_CAUSE) or (None, None)
    rows = [event_row(**{"caused_by_run": run_id, "caused_by_session": session_id, **fields}) for fields in events]
    session.connection().execute(_insert(session.get_bind().dialect.name, rows))
    written = session.info.setdefault(_WRITTEN, {})
    for row in rows:
        written.setdefault(row["type"], []).append(row["id"])
    session.info[_WAKE] = True


@event.listens_for(Session, "before_commit")
def _mark_bursts(session: Session) -> None:
    # Many events of one type in one transaction are a sync burst (an import flushes item by item), not that many
    # changes: they stay in the outbox, marked, and start nothing.
    from sqlalchemy import update

    if session.new or session.dirty or session.deleted:
        session.flush()  # the commit's own flush comes after this hook: its events count too
    written = session.info.pop(_WRITTEN, {})
    burst = [event_id for ids in written.values() if len(ids) > BULK_THRESHOLD for event_id in ids]
    for start in range(0, len(burst), 500):
        session.connection().execute(update(TriggerEvent.__table__).where(
            TriggerEvent.__table__.c.id.in_(burst[start:start + 500])).values(bulk=True))


@event.listens_for(Session, "after_commit")
def _wake_dispatcher(session: Session) -> None:
    if session.in_nested_transaction():  # a released savepoint: the outer transaction's cause and events stand
        return
    session.info.pop(_CAUSE, None)
    if session.info.pop(_WAKE, False):
        for waker in list(_WAKERS):
            waker()


@event.listens_for(Session, "after_rollback")
def _drop_pending(session: Session) -> None:
    # A savepoint flushes as it begins, so what is pending at its rollback is only the savepoint's own events.
    for key in (_PENDING,) if session.in_nested_transaction() else (_PENDING, _WAKE, _CAUSE, _WRITTEN):
        session.info.pop(key, None)


__all__ = ["BULK_THRESHOLD", "ITEM_FIELDS", "current_run", "emit_event", "event_row", "on_commit",
           "register_flush_events", "register_row_events", "registered_row_events", "running",
           "tool_call_cause", "unregister_row_events"]
