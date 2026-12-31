"""Writing trigger events: into the outbox in the producer's transaction (an event exists only if its change commits),
duplicates dropped by (Workspace, dedupe key) without failing the producer, and the dispatcher woken after commit."""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from typing import Any

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session, SessionTransaction

from ...time_utils import utc_now
from .trigger import TriggerEvent

MAX_DATA_BYTES = 16_000
BULK_THRESHOLD = 50
ITEM_FIELDS = ("id", "work_item_id", "title", "kind", "status", "lane", "assignee", "customer", "organization",
               "created_at", "updated_at", "link", "previous")
_PENDING = "trigger_events_pending"
_CAUSE = "trigger_events_caused_by_run"
# Event ids by type, held per transaction: a released savepoint hands its own to the transaction around it, a rolled
# back one drops only its own. An entry, even an empty one, wakes the dispatcher once the outermost transaction commits.
_WRITTEN = "trigger_events_written"
# The open savepoint an enclosing commit would release next.
_RELEASED_NEXT = "trigger_events_released_next"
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


def _innermost(session: Session) -> SessionTransaction | None:
    return session.get_nested_transaction() or session.get_transaction()


def _around(savepoint: SessionTransaction) -> SessionTransaction | None:
    outer = savepoint.parent
    while outer is not None and outer.parent is not None and not outer.nested:  # a flush's own marker holds nothing
        outer = outer.parent
    return outer


def _hold(session: Session, transaction: SessionTransaction | None, ids_by_type: dict[str, list[str]]) -> None:
    held = session.info.setdefault(_WRITTEN, {}).setdefault(transaction, {})
    for type_, ids in ids_by_type.items():
        held.setdefault(type_, []).extend(ids)


async def emit_event(db: AsyncSession, **event_fields: Any) -> str | None:
    # The new event's id, or None when the same change was already emitted (a replay is a no-op).
    run_id, session_id = db.sync_session.info.get(_CAUSE) or (None, None)
    row = event_row(**{"caused_by_run": run_id, "caused_by_session": session_id, **event_fields})
    dialect = db.get_bind().dialect.name
    inserted = (await db.execute(_insert(dialect, [row]).returning(TriggerEvent.id))).scalar_one_or_none()
    if inserted is not None:
        _hold(db.sync_session, _innermost(db.sync_session), {})  # wakes, but never counts towards a burst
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
    table = TriggerEvent.__table__
    inserted = session.connection().execute(
        _insert(session.get_bind().dialect.name, rows).returning(table.c.id, table.c.type)).all()
    if not inserted:  # every one was a duplicate
        return
    written: dict[str, list[str]] = {}
    for event_id, type_ in inserted:
        written.setdefault(type_, []).append(event_id)
    _hold(session, _innermost(session), written)


def _ends_transaction(session: Session) -> bool:
    # A commit announces itself before it releases the savepoints still open in it, innermost first, and each release
    # announces itself again. So a savepoint seen twice is released by an enclosing commit, and if the one around it is
    # announced next, by one further out. Only the outermost commit gets as far as the savepoint right below it, which
    # is the last chance to write: the outermost commit does not announce itself once more.
    savepoint = session.get_nested_transaction()
    if savepoint is None:
        return True
    if session.info.get(_RELEASED_NEXT) is not savepoint:
        session.info[_RELEASED_NEXT] = savepoint
        return False
    outer = _around(savepoint)
    if outer is None or outer.parent is None:
        return True
    session.info[_RELEASED_NEXT] = outer
    return False


@event.listens_for(Session, "before_commit")
def _mark_bursts(session: Session) -> None:
    # Many events of one type in one transaction are a sync burst (an import flushes item by item), not that many
    # changes: they stay in the outbox, marked, and start nothing.
    from sqlalchemy import update

    if not _ends_transaction(session):  # a savepoint's release: only the outermost commit knows the whole burst
        return
    if session.new or session.dirty or session.deleted:
        session.flush()  # the commit's own flush comes after this hook: its events count too
    # Marks made inside a last open savepoint go with it if it rolls back; the ids stay held, so a later commit decides
    # anew.
    written: dict[str, list[str]] = {}
    for held in session.info.get(_WRITTEN, {}).values():
        for type_, ids in held.items():
            written.setdefault(type_, []).extend(ids)
    burst = [event_id for ids in written.values() if len(ids) > BULK_THRESHOLD for event_id in ids]
    for start in range(0, len(burst), 500):
        session.connection().execute(update(TriggerEvent.__table__).where(
            TriggerEvent.__table__.c.id.in_(burst[start:start + 500])).values(bulk=True))


@event.listens_for(Session, "after_commit")
def _wake_dispatcher(session: Session) -> None:
    savepoint = session.get_nested_transaction()  # a released one is dispatched before it closes: still the innermost
    if savepoint is not None:  # the outer transaction's cause stands, and it takes over the savepoint's events
        written = session.info.get(_WRITTEN, {}).pop(savepoint, None)
        if written is not None:
            _hold(session, _around(savepoint), written)
        return
    session.info.pop(_CAUSE, None)
    if session.info.pop(_WRITTEN, None):
        for waker in list(_WAKERS):
            waker()


@event.listens_for(Session, "after_rollback")
def _drop_pending(session: Session) -> None:
    # A savepoint flushes as it begins, so what is pending at its rollback is only the savepoint's own events.
    for key in (_PENDING,) if session.in_nested_transaction() else (_PENDING, _CAUSE):
        session.info.pop(key, None)


@event.listens_for(Session, "after_transaction_end")
def _drop_written(session: Session, transaction: SessionTransaction) -> None:
    # What a commit has not taken by now was rolled back or abandoned.
    if transaction.parent is None or session.info.get(_RELEASED_NEXT) is transaction:
        session.info.pop(_RELEASED_NEXT, None)
    if transaction.parent is None:
        session.info.pop(_WRITTEN, None)
    elif written := session.info.get(_WRITTEN):
        written.pop(transaction, None)


__all__ = ["BULK_THRESHOLD", "FlushCollect", "ITEM_FIELDS", "MAX_DATA_BYTES", "RowCollect", "current_run",
           "emit_event", "event_row", "on_commit", "register_flush_events", "register_row_events",
           "registered_row_events", "running", "session_cause", "unregister_row_events"]
