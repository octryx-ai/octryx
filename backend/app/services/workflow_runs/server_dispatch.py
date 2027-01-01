"""A server phase turn and its dispatch marker commit together so recovery can identify unsent work."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import event, inspect, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session as OrmSession
from sqlalchemy.orm.attributes import set_committed_value

from ...models import DeviceJob, Project, Session, User, WorkflowRun
from ...models.runtime.flow_definition import FlowDefinitionVersion
from ..session_execution.turn_owner import current_turn_owner, live_turn_owners
from .access import run_access
from .definition_pin import PIN_KEY, definition_pin
from .states import STATUS_RUNNING

MAX_CLAIMS = 3
_CLAIM_KEYS = frozenset({"token", "owner", "dispatched", "definition"})


class DispatchClaimLostError(RuntimeError):
    pass


class DispatchDefinitionChangedError(RuntimeError):
    pass


async def may_dispatch(db: AsyncSession, run: WorkflowRun, thread: Session) -> bool:
    # The turn runs as the thread's person. Columns, not loaded rows: a copy may be from before a right was revoked.
    user = await db.get(User, thread.user_id)
    if user is None or not run.project_id:
        return False
    if (await db.scalar(select(Project.is_active).where(Project.id == run.project_id))) is not True:
        return False
    return await run_access(db, run, user) == "write"  # "none" for an inactive person


def claimed(marker: dict[str, Any], state: str, *, definition: str | None = None) -> dict[str, Any]:
    return {**released(marker, state), "token": uuid.uuid4().hex, "owner": current_turn_owner(),
            "attempts": int(marker.get("attempts") or 0) + 1, **({"definition": definition} if definition else {})}


def released(marker: dict[str, Any], state: str) -> dict[str, Any]:
    # An older replica copies the marker when it claims it: a leftover token would pass its turn off as never sent.
    return {**{key: value for key, value in marker.items() if key not in _CLAIM_KEYS}, "state": state}


def unsent(marker: dict[str, Any]) -> bool:
    # A claim without a token (written before dispatches were marked) proves nothing, so it is never "unsent".
    return bool(marker.get("token")) and not marker.get("dispatched")


async def abandoned(db: AsyncSession, marker: dict[str, Any]) -> bool:
    owner = str(marker.get("owner") or "")
    return unsent(marker) and bool(owner) and owner not in await live_turn_owners(db, [owner])


@contextmanager
def dispatch_marked(db: AsyncSession, *, key: str, run_id: str, session_id: str, token: str) -> Iterator[None]:
    def before_flush(session, _context, _instances) -> None:
        jobs = [row for row in (*session.new, *session.dirty)
                if isinstance(row, DeviceJob) and row.session_id == session_id]
        if any(job in session.new or job.status in DeviceJob.BUSY_STATUSES for job in jobs):
            _mark(session, key=key, run_id=run_id, token=token)

    event.listen(db.sync_session, "before_flush", before_flush)
    try:
        yield
    finally:
        event.remove(db.sync_session, "before_flush", before_flush)


def _mark(session: OrmSession, *, key: str, run_id: str, token: str) -> None:
    # Columns, not the loaded run: its copy is from before the claim's commit, and a refresh would drop its changes.
    row = session.execute(
        select(WorkflowRun.status, WorkflowRun.current_node_id, WorkflowRun.node_state, WorkflowRun.context,
               WorkflowRun.state_version, WorkflowRun.flow_definition_version_id)
        .where(WorkflowRun.id == run_id).with_for_update()).first()
    marker = dict(dict(row.context or {}).get(key) or {}) if row is not None else {}
    if marker.get("token") != token:
        raise DispatchClaimLostError(run_id)
    if marker.get("dispatched"):
        return  # a later flush of the same turn
    if row.status != STATUS_RUNNING or (marker.get("node_id"), marker.get("entry")) != (
            row.current_node_id, dict(row.node_state or {}).get("entry")):
        raise DispatchClaimLostError(run_id)
    _require_claimed_definition(session, run_id, row.flow_definition_version_id,
                                {dict(row.context).get(PIN_KEY), marker.get("definition")} - {None})
    context = {**row.context, key: {**marker, "dispatched": True}}
    marked = session.execute(
        update(WorkflowRun).where(WorkflowRun.id == run_id, WorkflowRun.state_version == row.state_version)
        .values(state_version=row.state_version + 1, context=context)
        .execution_options(synchronize_session=False))
    if marked.rowcount != 1:
        raise DispatchClaimLostError(run_id)
    _keep_mark(session, run_id, key, context)


def _require_claimed_definition(session: OrmSession, run_id: str, version_id: str | None, expected: set[str]) -> None:
    # Shared lock: the definition cannot change between this check and the commit of the job.
    stored = session.execute(select(FlowDefinitionVersion.definition_json).where(
        FlowDefinitionVersion.id == version_id).with_for_update(read=True)).one_or_none() if version_id else None
    if stored is None:
        if version_id or expected:
            raise DispatchDefinitionChangedError(run_id)
    elif expected - {definition_pin(stored[0])}:
        raise DispatchDefinitionChangedError(run_id)


def _keep_mark(session: OrmSession, run_id: str, key: str, context: dict[str, Any]) -> None:
    # A loaded run writes its whole context back, so its copy carries the mark too. Its state_version stays old on
    # purpose: the next ``lock_run`` then re-reads the rest of the row.
    run = session.identity_map.get(session.identity_key(WorkflowRun, run_id))
    if run is None:
        return
    if inspect(run).attrs.context.history.has_changes():
        run.context = {**dict(run.context or {}), key: context[key]}
    else:
        set_committed_value(run, "context", context)


__all__ = ["MAX_CLAIMS", "DispatchClaimLostError", "DispatchDefinitionChangedError", "abandoned", "claimed",
           "dispatch_marked", "may_dispatch", "released", "unsent"]
