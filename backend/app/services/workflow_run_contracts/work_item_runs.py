"""The port Work uses to start a run for one of its items and to read a run's phases; the caller supplies both."""

from __future__ import annotations

from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session, User, WorkflowRun, WorkItem


class WorkflowRunError(ValueError):
    def __init__(self, code: str, message: str, status_code: int = 409, *, persist: bool = False,
                 state: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code
        self.state = state
        # The refusal changed the run (a refreshed confirmation payload): the caller commits before answering.
        self.persist = persist


class StartWorkItemRun(Protocol):
    # A new chat session and the run bound to it; a refusal raises ``WorkflowRunError``.
    async def __call__(self, db: AsyncSession, *, user: User, item: WorkItem, workflow_key: str,
                       context: dict[str, Any]) -> tuple[WorkflowRun, Session]: ...


class ReadRunNodes(Protocol):
    async def __call__(self, db: AsyncSession, run: WorkflowRun) -> list[dict[str, Any]]: ...


__all__ = ["ReadRunNodes", "StartWorkItemRun", "WorkflowRunError"]
