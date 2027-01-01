"""Rows that may leave the instance. A copy cannot carry source permissions, so being admitted to a restricted
source is not enough: every linked source must be open to its whole Workspace, and that Workspace not private."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Project, User
from ....models.project.knowledge_bindings import KnowledgeWorkspaceBinding
from ....models.project.knowledge_source_acl import KnowledgeSourceAcl
from .linked_rows import LinkedRowReader
from .linked_sources import named_sources

_CHUNK = 400


def _refs(row: Any) -> set[str]:
    return {ref for ref in row.source_refs or () if isinstance(ref, str) and ref}


class PortableRowReader:

    def __init__(self, db: AsyncSession, user: User, project_ids: Iterable[str] | None) -> None:
        self._db = db
        self._readable = LinkedRowReader(db, user, project_ids)

    async def __call__(self, rows: Sequence[Any]) -> list[Any]:
        readable = await self._readable(rows)
        wanted: dict[str, set[str]] = defaultdict(set)
        for row in readable:
            wanted[row.project_id or ""].update(_refs(row))
        bound = {project_id: await self._bound_refs(project_id, refs) for project_id, refs in wanted.items() if refs}
        return [row for row in readable if not _refs(row) & bound.get(row.project_id or "", set())]

    async def _bound_refs(self, project_id: str, refs: set[str]) -> set[str]:
        names = await named_sources(self._db, refs, await self._projects(project_id))
        pairs = {pair for named in names.values() for pair in named}
        blocked = await self._restricted(pairs)
        private = await self._private({owner for owner, _ in pairs})
        return {
            ref for ref, named in names.items() if named & blocked or any(owner in private for owner, _ in named)
        }

    async def _projects(self, project_id: str) -> frozenset[str] | None:
        if not project_id:
            return None
        binding = KnowledgeWorkspaceBinding
        sources = await self._db.scalars(
            select(binding.source_project_id).where(binding.reader_project_id == project_id)
        )
        return frozenset({project_id, *sources})

    async def _restricted(self, pairs: set[tuple[str, str]]) -> set[tuple[str, str]]:
        acl, found = KnowledgeSourceAcl, set()
        keys = sorted({source_key for _, source_key in pairs})
        for start in range(0, len(keys), _CHUNK):
            statement = select(acl.project_id, acl.source_key).where(acl.source_key.in_(keys[start : start + _CHUNK]))
            found.update((owner, source_key) for owner, source_key in (await self._db.execute(statement)).all())
        return found & pairs

    async def _private(self, owners: set[str]) -> set[str]:
        if not owners:
            return set()
        statement = select(Project.id).where(Project.id.in_(owners), Project.access_mode == "private")
        return set((await self._db.scalars(statement)).all())


__all__ = ["PortableRowReader"]
