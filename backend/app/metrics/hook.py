"""The ORM hook: rows are read at the flush and counted when their outermost transaction commits, never before.
:mod:`app.orm` installs it at import, so it is active before the first session of any process."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Mapper, SessionTransaction
from sqlalchemy.orm import Session as OrmSession

from . import live_state, platform_metrics, row_counts

# Counts are held per transaction: a released savepoint hands its counts to the transaction around it, a rolled back one
# drops only its own.
_PENDING = "octryx_metrics_pending"


def on_commit(db: Any, count: Callable[[], None]) -> None:
    # Without a running transaction the count waits for the session's next outermost one; none is begun for it.
    _hold(getattr(db, "sync_session", db), count)


def _innermost(session: OrmSession) -> SessionTransaction | None:
    return session.get_nested_transaction() or session.get_transaction()


def _around(savepoint: SessionTransaction) -> SessionTransaction | None:
    outer = savepoint.parent
    while outer is not None and outer.parent is not None and not outer.nested:  # a flush's own marker holds nothing
        outer = outer.parent
    return outer


def _hold(session: OrmSession, count: Callable[[], None]) -> None:
    session.info.setdefault(_PENDING, {}).setdefault(_innermost(session), []).append(count)


def _collect(session: OrmSession, rows: Iterable[Any], handler: Callable[[OrmSession, Any, str], Any]) -> None:
    for row in rows:
        table = getattr(type(row), "__tablename__", None)
        if table is None:
            continue
        try:
            count = handler(session, row, table)
        except Exception:  # noqa: BLE001 - counting never breaks a write
            continue
        if count is not None:
            _hold(session, count)


def _live(session: OrmSession, row: Any, table: str) -> Callable[[], None] | None:
    return live_state.written(row, table, session)


def _after_flush(session: OrmSession, _context: Any) -> None:
    _collect(session, session.new, row_counts.inserted)
    _collect(session, session.dirty, row_counts.updated)
    _collect(session, list(session.new) + list(session.dirty), _live)
    _collect(session, session.new, lambda _session, row, table: platform_metrics.written(row, table, True))
    _collect(session, session.dirty, lambda _session, row, table: platform_metrics.written(row, table, False))


def _on_load(row: Any, _context: Any) -> None:
    try:
        live_state.loaded(row)
    except Exception:  # noqa: BLE001, S110 - remembering a name never breaks a load
        pass


def _after_commit(session: OrmSession) -> None:
    pending = session.info.get(_PENDING)
    if not pending:
        return
    transaction = _innermost(session)  # dispatched before the committed transaction closes: it is still the innermost
    counts = pending.pop(transaction, [])
    if transaction is not None and transaction.nested:
        if counts:
            pending.setdefault(_around(transaction), []).extend(counts)
        return
    for count in [*pending.pop(None, []), *counts]:  # None: held before this transaction began
        try:
            count()
        except Exception:  # noqa: BLE001, S112 - a broken count must not break the commit
            continue


def _after_transaction_end(session: OrmSession, transaction: SessionTransaction) -> None:
    # What a commit has not taken by now did not happen.
    if transaction.parent is None:
        session.info.pop(_PENDING, None)
    elif pending := session.info.get(_PENDING):
        pending.pop(transaction, None)


def install() -> None:
    if not event.contains(OrmSession, "after_flush", _after_flush):
        event.listen(OrmSession, "after_flush", _after_flush)
        event.listen(OrmSession, "after_commit", _after_commit)
        event.listen(OrmSession, "after_transaction_end", _after_transaction_end)
    if not event.contains(Mapper, "load", _on_load):  # the Workspaces and work items requests load anyway
        event.listen(Mapper, "load", _on_load)
