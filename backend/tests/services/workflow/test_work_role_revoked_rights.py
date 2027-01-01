"""A role edit judges the editor again under the role lock. Here the other change commits exactly when the edit asks for
the lock; ``test_work_role_revoked_rights_postgres`` lets PostgreSQL make the edit wait."""
from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterator
from typing import Any

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.runtime.work_role_model import WorkRole
from tests.alembic_model_parity_support import ScratchDatabase, migrated_database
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
from tests.support.work_role_startup_support import Factory, run_scenario


@pytest.fixture(scope="module")
def database(tmp_path_factory) -> Iterator[ScratchDatabase]:
    with migrated_database("sqlite", tmp_path_factory.mktemp("role-revoked")) as migrated:
        yield migrated


class _ChangedBeforeLock(AsyncSession):
    # Commits ``before_lock`` on another connection between the first check and the locked read.
    before_lock: Callable[[], Awaitable[None]]
    locks = 0

    async def get(self, entity: Any, ident: Any, **options: Any) -> Any:
        if entity is WorkRole and options.get("with_for_update"):
            self.locks += 1
            await self.before_lock()
        return await super().get(entity, ident, **options)


def _edit_during(database: ScratchDatabase, right: str, operation: str, change: Change | None) -> tuple:
    async def scenario(factory: Factory) -> tuple:
        world = await seed_world(factory, RIGHTS[right])

        async def before_lock() -> None:
            if change is not None:
                await commit_change(world, change)

        async with _ChangedBeforeLock(factory.kw["bind"], expire_on_commit=False) as db:
            db.before_lock = before_lock
            answer = await edit_role(db, world, operation)
            assert db.locks == 1
        return answer, await world.stored_role(), await world.audited_edits()

    return run_scenario(database, scenario)


@pytest.mark.parametrize("operation", EDITED)
@pytest.mark.parametrize("right", RIGHTS)
def test_an_edit_is_refused_once_the_right_is_gone(database, right, operation) -> None:
    assert _edit_during(database, right, operation, RIGHTS[right].revoke) == ("403 forbidden", UNCHANGED, 0)


@pytest.mark.parametrize("operation", EDITED)
@pytest.mark.parametrize("right", RIGHTS)
def test_an_edit_is_refused_once_the_account_is_deactivated(database, right, operation) -> None:
    assert _edit_during(database, right, operation, deactivate_account) == ("403 forbidden", UNCHANGED, 0)


@pytest.mark.parametrize("operation", EDITED)
@pytest.mark.parametrize("right", RIGHTS)
def test_an_editor_who_keeps_the_right_saves(database, right, operation) -> None:
    assert _edit_during(database, right, operation, None) == ("saved", EDITED[operation], 1)


@pytest.mark.parametrize("operation", EDITED)
def test_a_role_deleted_meanwhile_is_not_found(database, operation) -> None:
    async def delete_it(db: AsyncSession, world: RoleWorld) -> None:
        await db.execute(delete(WorkRole).where(WorkRole.id == world.role_id))

    assert _edit_during(database, "workspace_admin", operation, delete_it) == ("404 role_not_found", None, 0)
