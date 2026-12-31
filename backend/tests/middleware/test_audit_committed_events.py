"""Only a committed domain audit event replaces the generic audit row: a flushed one can still be rolled back, alone with
its savepoint or with the whole transaction."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import asynccontextmanager, contextmanager

import pytest
import pytest_asyncio
from sqlalchemy import select
from starlette.responses import Response

import app.middleware.audit.request_audit as audit_module
from app.models import AuditLog
from app.services.audit_trail.request_scope import AuditRequestScope, close_request_scope, open_request_scope
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
from tests.support.middleware_support import _build_request

DOMAIN_ACTION = "example.changed"
PATH = "/api/test"


@pytest_asyncio.fixture
async def actor(db) -> str:
    user_id = await seed_member(db, workspace_id=await seed_workspace(db), role="member")
    await db.commit()
    return user_id


@contextmanager
def _request() -> Iterator[AuditRequestScope]:
    try:
        yield open_request_scope()
    finally:
        close_request_scope()


async def _flush_event(db, actor: str, resource_type: str = "example") -> None:
    db.add(AuditLog(user_id=actor, action=DOMAIN_ACTION, resource_type=resource_type))
    await db.flush()


@pytest.mark.asyncio
async def test_a_flushed_event_counts_only_once_committed(db, actor):
    with _request() as scope:
        await _flush_event(db, actor)
        assert scope["domain_events"] == 0

        await db.commit()
        assert scope["domain_events"] == 1

        await db.commit()
        assert scope["domain_events"] == 1


@pytest.mark.asyncio
async def test_a_rolled_back_event_never_counts(db, actor):
    with _request() as scope:
        await _flush_event(db, actor)
        await db.rollback()
        assert scope["domain_events"] == 0

        await _flush_event(db, actor)
        await db.commit()
        assert scope["domain_events"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(("outcome", "expected"), [("commit", 1), ("rollback", 0)])
async def test_a_released_savepoint_follows_the_outer_transaction(db, actor, outcome, expected):
    with _request() as scope:
        savepoint = await db.begin_nested()
        await _flush_event(db, actor)
        await savepoint.commit()
        assert scope["domain_events"] == 0

        await getattr(db, outcome)()
        await db.commit()
        assert scope["domain_events"] == expected


@pytest.mark.asyncio
async def test_a_rolled_back_savepoint_drops_only_its_own_events(db, actor):
    with _request() as scope:
        await _flush_event(db, actor)
        savepoint = await db.begin_nested()
        await _flush_event(db, actor)
        await savepoint.rollback()
        await db.commit()

    assert scope["domain_events"] == 1


@pytest.mark.asyncio
async def test_an_inner_savepoint_goes_with_the_one_around_it(db, actor):
    with _request() as scope:
        outer = await db.begin_nested()
        inner = await db.begin_nested()
        await _flush_event(db, actor)
        await inner.commit()
        await outer.rollback()
        await db.commit()

    assert scope["domain_events"] == 0


@pytest.mark.asyncio
async def test_a_generic_row_is_no_domain_event(db, actor):
    with _request() as scope:
        await _flush_event(db, actor, resource_type="api")
        await db.commit()

    assert scope["domain_events"] == 0


@pytest.mark.asyncio
async def test_an_event_counts_for_the_request_that_wrote_it(db, actor):
    with _request() as first:
        await _flush_event(db, actor)
    with _request() as second:
        await db.commit()

    assert (first["domain_events"], second["domain_events"]) == (1, 0)


@pytest.mark.asyncio
@pytest.mark.parametrize(("outcome", "expected"), [
    ("commit", [DOMAIN_ACTION]),
    ("rollback", [f"POST {PATH}"]),
    ("savepoint_rollback", [f"POST {PATH}"]),
])
async def test_the_middleware_audits_a_request_whose_own_event_was_rolled_back(monkeypatch, db, actor, outcome,
                                                                               expected):
    @asynccontextmanager
    async def session_factory():
        yield db

    async def handler(_request):
        if outcome == "savepoint_rollback":
            savepoint = await db.begin_nested()
            await _flush_event(db, actor)
            await savepoint.rollback()
            await db.commit()
        else:
            await _flush_event(db, actor)
            await getattr(db, outcome)()
        return Response("ok", status_code=200)

    monkeypatch.setattr(audit_module, "async_session_factory", session_factory)

    await audit_module.audit_middleware(_build_request(PATH, method="POST"), handler)

    actions = (await db.execute(select(AuditLog.action).where(
        AuditLog.action.in_([DOMAIN_ACTION, f"POST {PATH}"])))).scalars().all()
    assert actions == expected
