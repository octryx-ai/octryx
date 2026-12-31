"""Harness for Knowledge Pack races: one isolated database per scenario, a transaction held open, and rivals that
PostgreSQL itself reports as blocked before the held one ends. Holds no tests by design."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import get_settings
from app.models import (
    EngineeringKnowledgePack,
    EngineeringKnowledgePackItem,
    EngineeringKnowledgePackVersion,
    Role,
    UserRole,
)
from app.services.engineering_knowledge.pack_access import PackAccessError
from tests.alembic_model_parity_support import ScratchDatabase, migrated_database, scratch_database
from tests.knowledge_evidence_seed_support import seed_outsider

WAIT_SECONDS = 30
_BACKEND_PID = text("SELECT pg_backend_pid()")
_BLOCKING_PIDS = text("SELECT pg_blocking_pids(:pid)")

Operation = Callable[[AsyncSession], Awaitable[Any]]


@dataclass(frozen=True)
class PackWorld:
    sessions: async_sessionmaker[AsyncSession]
    owner: str
    other: str
    admin: str

    async def commit(self, operation: Operation) -> Any:
        async with self.sessions() as db:
            result = await operation(db)
            await db.commit()
            return result

    # Every read below uses a fresh connection, so only committed rows answer.
    async def packs(self) -> list[tuple[str, str]]:
        async with self.sessions() as db:
            rows = await db.execute(select(EngineeringKnowledgePack.id, EngineeringKnowledgePack.created_by_user_id))
            return [tuple(row) for row in rows]

    async def versions(self) -> list[tuple[int, str, str]]:
        version = EngineeringKnowledgePackVersion
        async with self.sessions() as db:
            rows = await db.execute(
                select(version.version, version.status, version.created_by_user_id).order_by(version.version)
            )
            return [tuple(row) for row in rows]

    async def items(self) -> dict[str, str]:
        item = EngineeringKnowledgePackItem
        async with self.sessions() as db:
            rows = (await db.execute(select(item.item_key, item.content))).all()
            stored = {key: content for key, content in rows}
            assert len(stored) == len(rows), "an item key is stored twice"
            return stored


@dataclass(frozen=True)
class PackLab:
    template: ScratchDatabase
    directory: Path

    def run(self, scenario: Callable[[PackWorld], Awaitable[None]]) -> None:
        archive = self.directory / uuid.uuid4().hex / "artifacts"
        with (
            scratch_database(self.template.dialect, self.directory, template=self.template) as database,
            pytest.MonkeyPatch.context() as patch,
        ):
            patch.setattr(get_settings(), "artifact_store_dir", str(archive))
            asyncio.run(_play(database.url, scenario))


@contextmanager
def pack_lab(dialect: str, directory: Path) -> Iterator[PackLab]:
    with migrated_database(dialect, directory) as template:
        yield PackLab(template, directory)


async def _play(url: str, scenario: Callable[[PackWorld], Awaitable[None]]) -> None:
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with asyncio.timeout(WAIT_SECONDS):
            await scenario(await _seed_people(sessions))
    finally:
        await engine.dispose()


async def _seed_people(sessions: async_sessionmaker[AsyncSession]) -> PackWorld:
    async with sessions() as db:
        owner, other, admin = [await seed_outsider(db) for _ in range(3)]
        role_id = await db.scalar(select(Role.id).where(Role.name == "admin"))
        if role_id is None:
            role_id = str(uuid.uuid4())
            db.add(Role(id=role_id, name="admin"))
            await db.flush()
        db.add(UserRole(user_id=admin, role_id=role_id))
        await db.commit()
    return PackWorld(sessions, owner, other, admin)


@dataclass(frozen=True)
class _Rival:
    pid: int
    task: asyncio.Task[Any]


async def _compete(world: PackWorld, operation: Operation, announced: asyncio.Future[int]) -> Any:
    # A refusal is this rival's answer; every other error, a deadlock included, fails the test.
    async with world.sessions() as db:
        announced.set_result(await db.scalar(_BACKEND_PID))
        try:
            result = await operation(db)
        except (PackAccessError, HTTPException) as refusal:
            await db.rollback()
            return refusal
        await db.commit()
        return result


async def _wait_until_blocked(observer: AsyncSession, rivals: list[_Rival], holder_pid: int) -> None:
    contestants = {holder_pid, *(rival.pid for rival in rivals)}
    for rival in rivals:
        while not contestants.intersection(await observer.scalar(_BLOCKING_PIDS, {"pid": rival.pid}) or ()):
            if rival.task.done():
                raise AssertionError(f"a rival finished without waiting: {rival.task.result()!r}")


@asynccontextmanager
async def held(world: PackWorld, operation: Operation) -> AsyncIterator[tuple[AsyncSession, Any]]:
    async with world.sessions() as holder:
        yield holder, await operation(holder)


async def race(
    world: PackWorld, first: Operation, *rivals: Operation, commit: bool, meanwhile: Operation | None = None
) -> tuple[Any, list[Any]]:
    # ``meanwhile`` commits on its own connection once every rival waits for the held transaction.
    async with held(world, first) as (holder, result), world.sessions() as observer, asyncio.TaskGroup() as tasks:
        holder_pid = await holder.scalar(_BACKEND_PID)
        running: list[_Rival] = []
        for operation in rivals:
            announced = asyncio.get_running_loop().create_future()
            task = tasks.create_task(_compete(world, operation, announced))
            running.append(_Rival(await announced, task))
        await _wait_until_blocked(observer, running, holder_pid)
        if meanwhile is not None:
            await world.commit(meanwhile)
        await (holder.commit() if commit else holder.rollback())
    return result, [rival.task.result() for rival in running]


__all__ = ["Operation", "PackLab", "PackWorld", "held", "pack_lab", "race"]
