"""What a request's own code tells the generic audit: its domain audit events and the actor its route verified."""

from __future__ import annotations

from contextvars import ContextVar
from functools import partial
from typing import Any, TypedDict

from sqlalchemy import event
from sqlalchemy.orm import object_session

from ...metrics.hook import on_commit
from ...models import AuditLog

MIDDLEWARE_RESOURCE_TYPE = "api"


class AuditRequestScope(TypedDict):
    domain_events: int
    verified_actor: str | None


_SCOPE: ContextVar[AuditRequestScope | None] = ContextVar("audit_request_scope", default=None)


def open_request_scope() -> AuditRequestScope:
    holder: AuditRequestScope = {"domain_events": 0, "verified_actor": None}
    _SCOPE.set(holder)
    return holder


def close_request_scope() -> None:
    _SCOPE.set(None)


def record_verified_actor(user_id: str) -> None:
    # Only for code that has just checked the credential: never a claim or header value that nothing verified.
    holder = _SCOPE.get()
    if holder is not None:
        holder["verified_actor"] = str(user_id)


def _count_domain_event(holder: AuditRequestScope) -> None:
    holder["domain_events"] += 1


@event.listens_for(AuditLog, "after_insert")
def _audit_row_inserted(_mapper: Any, _connection: Any, row: AuditLog) -> None:
    # A flushed row can still be rolled back, alone with its savepoint or with everything: only a commit counts it, for
    # the request that wrote it.
    holder = _SCOPE.get()
    session = object_session(row)
    if holder is not None and session is not None and row.resource_type != MIDDLEWARE_RESOURCE_TYPE:
        on_commit(session, partial(_count_domain_event, holder))
