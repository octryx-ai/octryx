"""Cycle check over the stored dependencies between Actions."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import TaskDependency


async def creates_task_dependency_cycle(db: AsyncSession, *, task_id: str) -> bool:
    rows = (await db.execute(select(TaskDependency.task_id, TaskDependency.depends_on_task_id))).all()
    graph: dict[str, set[str]] = {}
    for source, target in rows:
        graph.setdefault(str(source), set()).add(str(target))

    visited: set[str] = set()
    stack: set[str] = set()

    def walk(node: str) -> bool:
        if node in stack:
            return True
        if node in visited:
            return False
        visited.add(node)
        stack.add(node)
        for neighbor in graph.get(node, set()):
            if walk(neighbor):
                return True
        stack.remove(node)
        return False

    return walk(task_id)
