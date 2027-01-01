"""A platform start upgrades the role catalog while processes of an earlier release still edit it without the role lock.
Every participant has a PostgreSQL connection of its own; the starts are real ones."""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.models.runtime.work_role_model import WorkRole, WorkRoleFunction
from app.services.data_access import platform_maintenance
from app.services.work_role_model import admin_catalog
from app.services.work_role_model.errors import WorkRoleError, require_scope_admin
from app.services.work_role_seeds import catalog_lock
from app.services.work_role_seeds.seeding import upgrade_seed_catalog
from tests.alembic_model_parity_support import (
    ScratchDatabase,
    migrated_database,
    requires_postgres,
    scratch_database,
)
from tests.support.work_role_startup_support import (
    MIGRATED,
    NEW_FUNCTIONS,
    SEEDED,
    Factory,
    as_before_the_upgrade,
    backend_pid,
    edit_engineer,
    recorded_upgrades,
    role_links,
    run_scenario,
    running,
    start_platform,
    stored_rows,
    wait_blocked_by,
)

ENGINEER = "SELECT version, is_active, delivery_connections FROM work_roles WHERE key = 'engineer'"


@pytest.fixture(scope="module")
def postgres_template(tmp_path_factory) -> Iterator[ScratchDatabase]:
    with migrated_database("postgresql", tmp_path_factory.mktemp("role-mixed-pg")) as database:
        yield database


@pytest.fixture
def postgres(postgres_template: ScratchDatabase, tmp_path: Path) -> Iterator[ScratchDatabase]:
    with scratch_database("postgresql", tmp_path, template=postgres_template) as copy:
        yield copy


class _EarlierRelease:
    # The role edit of release 0.0.3: no lock and no second read. It can be held between its read and its write.

    def __init__(self) -> None:
        self.read_by: asyncio.Future[int] = asyncio.get_running_loop().create_future()
        self.may_write = asyncio.Event()

    async def role_for_edit(self, db: AsyncSession, user: User, role: WorkRole, setting: str) -> WorkRole:
        await require_scope_admin(db, user, role.project_id, setting)
        self.read_by.set_result(await backend_pid(db))
        await self.may_write.wait()
        return role

    async def pid_after_read(self, editing: asyncio.Task) -> int:
        await asyncio.wait({editing, self.read_by}, return_when=asyncio.FIRST_COMPLETED)
        if not self.read_by.done():
            raise AssertionError(f"the edit ended before its read: {editing.result()!r}")
        return self.read_by.result()


async def _edit(factory: Factory, change: dict[str, Any]) -> str:
    async with factory() as db:
        try:
            await edit_engineer(db, change)
        except WorkRoleError as error:
            return error.code
        await db.commit()
    return "saved"


async def _read(db: AsyncSession, model: type) -> None:
    async with platform_maintenance("test: a request reads the role catalog"):
        await db.execute(select(model.id))


def _upgraded_beside(postgres: ScratchDatabase, scenario: Callable[[Factory], Awaitable[Any]]) -> Any:
    async def existing_install(factory: Factory) -> Any:
        await as_before_the_upgrade(factory)
        return await scenario(factory)

    return run_scenario(postgres, existing_install)


def test_the_lock_names_every_catalog_table_and_excludes_readers() -> None:
    statement = catalog_lock._LockTables(catalog_lock.CATALOG_TABLES).compile(dialect=postgresql.dialect())
    assert str(statement) == ("LOCK TABLE work_roles, work_role_functions, work_role_function_links "
                              "IN ACCESS EXCLUSIVE MODE")


@requires_postgres
@pytest.mark.parametrize(("change", "functions", "stored"), [
    ({"command_policy": {"deny": ["git push*"]}}, MIGRATED["engineer"], (2, True, "all")),
    ({"delivery_connections": "selected", "connection_ids": []}, MIGRATED["engineer"], (2, True, "selected")),
    ({"is_active": False}, MIGRATED["engineer"], (2, False, "all")),
    ({"function_keys": ["read"]}, {"read"}, (2, True, "all")),
], ids=["commands", "connections", "inactive", "functions"])
def test_a_role_an_earlier_release_is_restricting_gets_nothing_added(
        postgres: ScratchDatabase, monkeypatch, change, functions, stored) -> None:
    async def scenario(factory: Factory):
        earlier = _EarlierRelease()
        monkeypatch.setattr(admin_catalog, "role_locked_for_edit", earlier.role_for_edit)
        async with running(_edit(factory, change)) as editing:
            holder = await earlier.pid_after_read(editing)
            async with running(start_platform(factory)) as starting:
                await wait_blocked_by(factory, holder, starting)
                earlier.may_write.set()
                answer = await editing
                await starting
        return answer, await role_links(factory), await stored_rows(factory, ENGINEER), \
            await recorded_upgrades(factory)

    answer, links, engineer, upgrades = _upgraded_beside(postgres, scenario)
    assert answer == "saved"
    assert links["engineer"] == functions and engineer == [stored]
    assert links["workspace_admin"] == SEEDED["workspace_admin"] and upgrades == [("Workspace admin", None)]


@requires_postgres
def test_an_earlier_release_that_reads_during_the_upgrade_gets_a_version_conflict(
        postgres: ScratchDatabase, monkeypatch) -> None:
    async def scenario(factory: Factory):
        earlier = _EarlierRelease()
        earlier.may_write.set()
        monkeypatch.setattr(admin_catalog, "role_locked_for_edit", earlier.role_for_edit)
        async with factory() as db, platform_maintenance("test: an upgrade that has not committed yet"):
            await upgrade_seed_catalog(db)
            async with running(_edit(factory, {"command_policy": {"deny": ["git push*"]}})) as editing:
                await wait_blocked_by(factory, await backend_pid(db), editing)
                await db.commit()
                answer = await editing
        return answer, await role_links(factory)

    assert _upgraded_beside(postgres, scenario) == ("version_conflict", SEEDED)


@requires_postgres
def test_an_open_change_of_a_function_keeps_the_roles_that_hold_it_as_they_are(postgres: ScratchDatabase) -> None:
    async def scenario(factory: Factory):
        async with factory() as db:
            async with platform_maintenance("test: an admin edits a tool set"):
                admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
                function = (await db.execute(select(WorkRoleFunction.id).where(
                    WorkRoleFunction.key == "delivery"))).scalar_one()
                await admin_catalog.set_function_tools(
                    db, admin, function, {"tools": ["connector:jira:write"], "expected_tools_version": 1})
            async with running(start_platform(factory)) as starting:
                await wait_blocked_by(factory, await backend_pid(db), starting)
                await db.commit()
                await starting
        return await role_links(factory), await recorded_upgrades(factory)

    assert _upgraded_beside(postgres, scenario) == (MIGRATED, [])


@requires_postgres
def test_a_start_gives_up_on_a_catalog_that_stays_in_use_and_the_next_one_upgrades(
        postgres: ScratchDatabase, monkeypatch) -> None:
    async def scenario(factory: Factory):
        with monkeypatch.context() as patch:
            patch.setattr(catalog_lock, "GIVE_UP_AFTER_SECONDS", 0.5)
            async with factory() as db:
                await _read(db, WorkRole)
                await start_platform(factory)
                functions = await stored_rows(factory, "SELECT key FROM work_role_functions")
                skipped = await role_links(factory), await recorded_upgrades(factory)
        await start_platform(factory)
        return skipped, {key for key, in functions}, await role_links(factory)

    skipped, functions, links = _upgraded_beside(postgres, scenario)
    assert skipped == (MIGRATED, []) and not functions & NEW_FUNCTIONS
    assert links == SEEDED


@requires_postgres
def test_a_request_that_reads_the_tables_in_another_order_is_never_the_deadlock_victim(
        postgres: ScratchDatabase) -> None:
    async def scenario(factory: Factory):
        async with factory() as db:
            await _read(db, WorkRoleFunction)
            async with running(start_platform(factory)) as starting:
                await wait_blocked_by(factory, await backend_pid(db), starting)
                # An attempt holds the roles while it waits for this transaction: a read during it closes the circle.
                await _read(db, WorkRole)
                await db.commit()
                await starting
        return await role_links(factory)

    assert _upgraded_beside(postgres, scenario) == SEEDED


@requires_postgres
def test_a_start_with_nothing_to_upgrade_does_not_wait_for_readers(postgres: ScratchDatabase, monkeypatch) -> None:
    async def scenario(factory: Factory):
        await start_platform(factory)

        async def never(_db: AsyncSession) -> bool:
            raise AssertionError("the catalog was locked")

        monkeypatch.setattr("app.services.work_role_seeds.seeding.lock_role_catalog", never)
        async with factory() as db:
            await _read(db, WorkRole)
            await start_platform(factory)
        return await role_links(factory)

    assert _upgraded_beside(postgres, scenario) == SEEDED


@requires_postgres
def test_a_transaction_with_an_older_snapshot_upgrades_nothing(postgres: ScratchDatabase) -> None:
    async def scenario(factory: Factory):
        async with factory() as db, platform_maintenance("test: an upgrade on an older snapshot"):
            await db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
            await upgrade_seed_catalog(db)
            await db.commit()
        return await role_links(factory)

    assert _upgraded_beside(postgres, scenario) == MIGRATED
