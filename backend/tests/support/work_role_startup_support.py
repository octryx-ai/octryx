"""Real platform starts on a scratch database, and the role catalog they leave behind."""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine, Iterator
from contextlib import asynccontextmanager, contextmanager
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

import app.runtime_setup as runtime_setup
from app.db import core as db_core
from app.db import startup as db_startup
from app.models import User
from app.models.runtime.work_role_model import WorkRole
from app.services.data_access import platform_maintenance, request_scope
from app.services.work_role_model.admin_catalog import update_role
from app.services.work_role_model.seeds import SEED_ROLES
from tests.alembic_model_parity_support import ScratchDatabase

NEW_FUNCTIONS = {"code_checkpoints", "knowledge_pack_drafts", "design_trace_sync"}
SEEDED = {seed.key: set(seed.functions) for seed in SEED_ROLES}
MIGRATED = {key: functions - NEW_FUNCTIONS for key, functions in SEEDED.items()}
WAIT_SECONDS = 60
BLOCKED_DEADLINE_SECONDS = 20
_WAITING_FOR_CATALOG = text(
    "SELECT count(*) FROM pg_locks WHERE NOT granted AND locktype = 'relation' "
    "AND database = (SELECT oid FROM pg_database WHERE datname = current_database()) "
    "AND relation IN (to_regclass('work_roles'), to_regclass('work_role_functions'), "
    "to_regclass('work_role_function_links')) AND :holder = ANY(pg_blocking_pids(pid))")

Factory = async_sessionmaker[AsyncSession]


@contextmanager
def _app_database(engine: AsyncEngine, factory: Factory, url: str) -> Iterator[None]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(db_core, "async_engine", engine)
        patch.setattr(db_startup, "async_engine", engine)
        patch.setattr(db_core, "async_session_factory", factory)
        patch.setattr(db_core, "_is_sqlite", engine.dialect.name == "sqlite")
        patch.setattr(db_core.settings, "database_url", url)
        patch.setattr(runtime_setup, "ensure_chat_frontend_built", lambda: None)
        yield


def run_scenario(database: ScratchDatabase, scenario: Callable[[Factory], Awaitable[Any]]) -> Any:
    async def run() -> Any:
        engine = create_async_engine(database.url)
        db_core.configure_sqlite_connections(engine)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            with _app_database(engine, factory, database.url):
                return await asyncio.wait_for(scenario(factory), WAIT_SECONDS)
        finally:
            await engine.dispose()

    return asyncio.run(run())


async def start_platform(factory: Factory) -> None:
    # The production start up to its workers: startup lock, schema check, seeding as the platform.
    async def later() -> None:
        return None

    process = SimpleNamespace(async_session_factory=factory, _prepare_database=later, _start_workers=later)
    with request_scope():
        await runtime_setup.PlatformRuntime.startup(process)


async def execute_sql(factory: Factory, *statements: str) -> None:
    async with factory() as db:
        connection = await db.connection()
        for statement in statements:
            await connection.execute(text(statement))
        await db.commit()


async def stored_rows(factory: Factory, statement: str) -> list[tuple]:
    async with factory() as db:
        return [tuple(row) for row in (await (await db.connection()).execute(text(statement))).all()]


async def role_links(factory: Factory) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for role, function in await stored_rows(
            factory, "SELECT r.key, f.key FROM work_roles r JOIN work_role_function_links l ON l.role_id = r.id "
                     "JOIN work_role_functions f ON f.id = l.function_id"):
        found.setdefault(role, set()).add(function)
    return found


async def recorded_upgrades(factory: Factory) -> list[tuple]:
    return await stored_rows(factory, "SELECT target_label, actor_user_id FROM work_role_audit_events "
                                      "WHERE action = 'role.seed_upgraded' ORDER BY target_label")


async def as_before_the_upgrade(factory: Factory) -> None:
    # An existing install: it has its admin user, and the catalog of the migrations.
    await start_platform(factory)
    await execute_sql(
        factory, "DELETE FROM work_role_function_links WHERE function_id IN (SELECT id FROM work_role_functions "
                 "WHERE key IN ('code_checkpoints', 'knowledge_pack_drafts', 'design_trace_sync'))",
        "DELETE FROM work_role_functions WHERE key IN "
        "('code_checkpoints', 'knowledge_pack_drafts', 'design_trace_sync')",
        "UPDATE work_roles SET version = 1", "DELETE FROM work_role_audit_events")


async def edit_engineer(db: AsyncSession, change: dict[str, Any]) -> None:
    async with platform_maintenance("test: an admin edits a role"):
        admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
        role = (await db.execute(select(WorkRole.id).where(WorkRole.key == "engineer"))).scalar_one()
        await update_role(db, admin, role, {**change, "expected_version": 1})


@asynccontextmanager
async def running(work: Coroutine[Any, Any, Any]) -> AsyncIterator[asyncio.Task]:
    # Run ``work`` beside the test. Whatever fails in the block, the task is over when the block is left.
    task = asyncio.create_task(work)
    try:
        yield task
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def backend_pid(db: AsyncSession) -> int:
    return (await db.execute(select(func.pg_backend_pid()))).scalar_one()


async def wait_blocked_by(factory: Factory, holder: int, waiting: asyncio.Task) -> None:
    # Return once PostgreSQL itself reports a session that waits for a role catalog table because of ``holder``.
    try:
        async with asyncio.timeout(BLOCKED_DEADLINE_SECONDS), factory() as db:
            connection = await db.connection()
            while not (await connection.execute(_WAITING_FOR_CATALOG, {"holder": holder})).scalar_one():
                if waiting.done():
                    raise AssertionError(f"it ended without waiting for the role catalog: {waiting.result()!r}")
                await asyncio.sleep(0.05)
    except TimeoutError:
        raise AssertionError(f"no session waited for the role catalog because of backend {holder}") from None
