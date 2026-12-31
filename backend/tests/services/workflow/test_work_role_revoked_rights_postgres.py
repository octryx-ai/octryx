"""Revoke access while a role edit waits on a foreign key lock without changing the role version."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator

import pytest
from sqlalchemy import text

from app.models.runtime.work_role_model import WorkRoleAssignment
from app.services.data_access import platform_maintenance
from tests.alembic_model_parity_support import ScratchDatabase, migrated_database, requires_postgres
from tests.support.work_role_revocation_support import (
    EDITED,
    RIGHTS,
    UNCHANGED,
    Change,
    RoleWorld,
    commit_change,
    deactivate_account,
    edit_role,
    seed_world,
)
from tests.support.work_role_startup_support import Factory, backend_pid, run_scenario, running

pytestmark = requires_postgres
BLOCKED_DEADLINE_SECONDS = 20
_BLOCKED_BY = text("SELECT CAST(:holder AS integer) = ANY(pg_blocking_pids(CAST(:waiting AS integer)))")


@pytest.fixture(scope="module")
def database(tmp_path_factory) -> Iterator[ScratchDatabase]:
    with migrated_database("postgresql", tmp_path_factory.mktemp("role-revoked-pg")) as migrated:
        yield migrated


async def _wait_until_blocked(factory: Factory, *, holder: int, waiting: int, edit: asyncio.Task) -> None:
    async with asyncio.timeout(BLOCKED_DEADLINE_SECONDS), factory() as observer:
        connection = await observer.connection()
        while not (await connection.execute(_BLOCKED_BY, {"holder": holder, "waiting": waiting})).scalar_one():
            if edit.done():
                raise AssertionError(f"the edit ended without waiting for the role: {edit.result()!r}")
            await asyncio.sleep(0.02)


def _open_assignment(world: RoleWorld) -> WorkRoleAssignment:
    # Inactive, so that a deletion is not refused because the role is in use.
    return WorkRoleAssignment(project_id=world.workspace_id, role_id=world.role_id, subject_kind="user",
                              user_id=world.colleague_id, subject_key=world.colleague_id, is_active=False)


def _edit_while_waiting(database: ScratchDatabase, right: str, operation: str, change: Change | None) -> tuple:
    async def scenario(factory: Factory) -> tuple:
        world = await seed_world(factory, RIGHTS[right])
        async with factory() as holder, factory() as editing:
            async with platform_maintenance("test: an assignment that has not committed yet"):
                holder.add(_open_assignment(world))
                await holder.flush()
            holder_pid, editing_pid = await backend_pid(holder), await backend_pid(editing)
            async with running(edit_role(editing, world, operation)) as edit:
                await _wait_until_blocked(factory, holder=holder_pid, waiting=editing_pid, edit=edit)
                if change is not None:
                    await commit_change(world, change)
                assert not edit.done()
                await holder.commit()
                answer = await edit
        return answer, await world.stored_role(), await world.audited_edits()

    return run_scenario(database, scenario)


@pytest.mark.parametrize("operation", EDITED)
@pytest.mark.parametrize("right", RIGHTS)
def test_an_edit_that_waited_is_refused_once_the_right_is_gone(database, right, operation) -> None:
    assert _edit_while_waiting(database, right, operation, RIGHTS[right].revoke) == ("403 forbidden", UNCHANGED, 0)


@pytest.mark.parametrize("operation", EDITED)
@pytest.mark.parametrize("right", RIGHTS)
def test_an_edit_that_waited_is_refused_once_the_account_is_deactivated(database, right, operation) -> None:
    assert _edit_while_waiting(database, right, operation, deactivate_account) == ("403 forbidden", UNCHANGED, 0)


@pytest.mark.parametrize("operation", EDITED)
def test_an_edit_that_waited_is_saved_when_the_right_remains(database, operation) -> None:
    assert _edit_while_waiting(database, "platform_admin", operation, None) == ("saved", EDITED[operation], 1)
