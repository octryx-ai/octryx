"""Harness for the plugin event races on real PostgreSQL: the production router over its own committed Workspace, a
session that stops right before its commit, and lock waits read from the server. Holds no tests by design."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import delete, or_, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.api.routes.integrations.plugin_events import router
from app.db import get_db
from app.models import (
    AuditLog,
    PluginInstall,
    Project,
    SecretAccessAuditLog,
    StoredSecret,
    TriggerEvent,
    User,
    UserProject,
)
from app.services.auth import get_current_user
from app.services.inbound_alerts.signature import sign_timestamped
from app.services.plugins.manifest_parse import parse_manifest
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
from tests.knowledge_retention_postgres_support import postgres_sessions

EVENTS = "/api/v1/plugin-events"
WAIT_SECONDS = 30
MANIFEST = """
apiVersion: octryx.ai/plugin/v1
id: sample.mail
name: Mail
version: 0.1.0
publisher: Sample
contributes:
  triggers:
    - {type: mail.received, title: A mail arrives, subject_kind: mail, fields: [mailbox]}
"""
_BLOCKED_BY = text("SELECT count(*) FROM pg_stat_activity WHERE CAST(:holder AS integer) = ANY(pg_blocking_pids(pid))")


class Hold:
    # Stops one transaction right before its commit: its rows are written and its locks held until ``release``.

    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.backend_pid = 0
        self._reached, self._released = asyncio.Event(), asyncio.Event()

    async def pause(self, session: AsyncSession) -> None:
        await session.flush()
        self.backend_pid = int((await session.execute(text("SELECT pg_backend_pid()"))).scalar_one())
        self._reached.set()
        await self._released.wait()
        if self.fail:
            raise ConnectionError("the held transaction is lost before its commit")

    async def reached_by(self, holder: asyncio.Task) -> None:
        # A holder that ends without reaching its commit fails the test at once, with its own answer.
        reached = asyncio.create_task(self._reached.wait())
        try:
            await asyncio.wait({reached, holder}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            reached.cancel()
        if not self._reached.is_set():
            raise AssertionError(f"the holder ended before its commit: {holder.result()!r}")

    def release(self) -> None:
        self._released.set()


class _HeldSession(AsyncSession):
    hold: Hold | None = None

    async def commit(self) -> None:
        if self.hold is not None:
            await self.hold.pause(self)
        await super().commit()


@dataclass
class PluginWorkspace:
    engine: AsyncEngine
    workspace_id: str
    install_id: str
    user: User

    def session(self) -> AsyncSession:
        return AsyncSession(self.engine, expire_on_commit=False)

    async def _post(self, path: str, *, hold: Hold | None = None, **request) -> Response:
        # One app per request, so the hold reaches exactly this request's own session and connection.
        async def request_db() -> AsyncIterator[AsyncSession]:
            async with _HeldSession(self.engine, expire_on_commit=False) as session:
                session.hold = hold
                yield session

        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_db] = request_db
        app.dependency_overrides[get_current_user] = lambda: self.user
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post(f"{EVENTS}/{self.install_id}{path}", **request)

    async def push(self, secret: str, event_id: str, *, hold: Hold | None = None) -> Response:
        raw = json.dumps({"id": event_id, "type": "mail.received", "occurred_at": "2026-11-30T08:00:00Z",
                          "subject": {"id": event_id}, "data": {"mailbox": "support"}}).encode()
        stamp = str(int(time.time()))
        return await self._post("", hold=hold, content=raw, headers={
            "x-octryx-timestamp": stamp, "x-octryx-signature": sign_timestamped(secret, stamp, raw)})

    async def rotate(self, *, hold: Hold | None = None) -> Response:
        return await self._post("/secret", hold=hold)

    async def new_secret(self) -> str:
        issued = await self.rotate()
        assert issued.status_code == 201, issued.status_code
        return issued.json()["event_secret"]

    async def stored(self) -> list[tuple[str, str]]:
        # On a fresh connection: only committed rows answer.
        async with self.session() as session:
            rows = await session.execute(select(TriggerEvent.id, TriggerEvent.subject_id).where(
                TriggerEvent.project_id == self.workspace_id).order_by(TriggerEvent.subject_id))
            return [tuple(row) for row in rows]

    async def wait_blocked(self, hold: Hold, waiters: Iterable[asyncio.Task]) -> None:
        # Returns once PostgreSQL itself reports every waiter's connection blocked by the held one.
        waiting = list(waiters)
        async with self.engine.connect() as connection:
            # Autocommit: pg_stat_activity is a snapshot per transaction.
            observer = await connection.execution_options(isolation_level="AUTOCOMMIT")
            while (await observer.execute(_BLOCKED_BY, {"holder": hold.backend_pid})).scalar_one() < len(waiting):
                early = next((task for task in waiting if task.done()), None)
                if early is not None:
                    raise AssertionError(f"a request finished without waiting for the held one: {early.result()!r}")


async def _seed(session: AsyncSession) -> tuple[str, str, User]:
    workspace_id = await seed_workspace(session)
    user_id = await seed_member(session, workspace_id=workspace_id, role="admin")
    install = PluginInstall(
        id=str(uuid.uuid4()), plugin_key="sample.mail", name="Mail", version="0.1.0", publisher="Sample",
        scope="workspace", scope_key=workspace_id, workspace_id=workspace_id, package_digest="sha256:test",
        consent_digest="sha256:test", manifest_json=parse_manifest(MANIFEST).as_dict(), installed_by=user_id)
    session.add(install)
    await session.commit()
    return workspace_id, install.id, await session.get(User, user_id)


async def _purge(session: AsyncSession, workspace_id: str, user_id: str) -> None:
    # Only this Workspace's rows, children before what they point at.
    for model, owned in (
        (TriggerEvent, TriggerEvent.project_id == workspace_id),
        (SecretAccessAuditLog, SecretAccessAuditLog.project_id == workspace_id),
        (StoredSecret, StoredSecret.project_id == workspace_id),
        (AuditLog, or_(AuditLog.project_id == workspace_id, AuditLog.user_id == user_id)),
        (PluginInstall, PluginInstall.workspace_id == workspace_id),
        (UserProject, UserProject.project_id == workspace_id),
        (User, User.id == user_id),
        (Project, Project.id == workspace_id),
    ):
        await session.execute(delete(model).where(owned).execution_options(synchronize_session=False))
    await session.commit()


@asynccontextmanager
async def plugin_workspace() -> AsyncIterator[PluginWorkspace]:
    engine, factory = postgres_sessions()
    try:
        async with factory() as session:
            workspace_id, install_id, user = await _seed(session)
        try:
            async with asyncio.timeout(WAIT_SECONDS):
                yield PluginWorkspace(engine, workspace_id, install_id, user)
        finally:
            async with factory() as session:
                await _purge(session, workspace_id, user.id)
    finally:
        await engine.dispose()
