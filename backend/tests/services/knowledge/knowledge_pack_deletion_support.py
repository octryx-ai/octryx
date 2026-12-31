"""The admin requests and committed states the Knowledge Pack deletion tests share. Holds no tests by design."""

from __future__ import annotations

import pytest
from sqlalchemy import delete, func, select, update

from app.models import EngineeringKnowledgeRetrievalIndex, User, UserRole
from app.services.admin.engineering_knowledge.knowledge_pack_versions import assign_engineering_knowledge_pack_version
from app.services.admin.engineering_knowledge.knowledge_packs import delete_engineering_knowledge_pack
from tests.services.knowledge.knowledge_pack_race_operations_support import publish, seed_submittable_draft, submit
from tests.services.knowledge.knowledge_pack_race_support import Operation, PackWorld

REVOKED = pytest.mark.parametrize("revoked", ["admin_role", "account"])


def revoke(person: str, revoked: str) -> Operation:
    async def operation(db) -> None:
        if revoked == "admin_role":
            await db.execute(delete(UserRole).where(UserRole.user_id == person))
        else:
            await db.execute(update(User).where(User.id == person).values(is_active=False))

    return operation


def delete_pack(admin: str, pack_id: str) -> Operation:
    async def operation(db):
        return await delete_engineering_knowledge_pack(db, pack_id=pack_id, admin_id=admin)

    return operation


def assign(admin: str, version_id: str, status: str = "active") -> Operation:
    async def operation(db):
        payload = {"scope_type": "global", "assignment_status": status}
        return await assign_engineering_knowledge_pack_version(
            db, version_id=version_id, admin_id=admin, payload=payload
        )

    return operation


async def count(world: PackWorld, model) -> int:
    async with world.sessions() as db:
        return await db.scalar(select(func.count()).select_from(model))


async def submitted_pack(world: PackWorld) -> tuple[str, str]:
    version_id = await seed_submittable_draft(world)
    answer = await world.commit(submit(world.owner, version_id))
    assert answer["status"] == "pending_review", answer
    ((pack_id, _creator),) = await world.packs()
    return pack_id, version_id


async def published_pack(world: PackWorld) -> tuple[str, str]:
    pack_id, version_id = await submitted_pack(world)
    await world.commit(publish(world.admin, version_id))
    assert await count(world, EngineeringKnowledgeRetrievalIndex) > 0
    return pack_id, version_id


async def assert_nothing_left(world: PackWorld) -> None:
    assert (await world.packs(), await world.versions(), await world.items()) == ([], [], {})
    assert await count(world, EngineeringKnowledgeRetrievalIndex) == 0


__all__ = [
    "REVOKED",
    "assert_nothing_left",
    "assign",
    "count",
    "delete_pack",
    "published_pack",
    "revoke",
    "submitted_pack",
]
