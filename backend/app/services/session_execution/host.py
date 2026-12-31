"""The session operations used by workers and workflow execution."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from ...models import User
    from ...schemas.operations.session import MessageResponse
    from ..session_contracts.turn_end import CompletedTurnHandler, UnfinishedTurnHandler
    from ..session_contracts.turn_refusals import TurnRefusal


class SessionMessages(Protocol):
    async def send_session_message(
        self, db: AsyncSession, *, session_id: str, content: str, user_id: str,
        project_id: str | None, runtime_target_id: str | None, session_factory: Any,
        on_turn_unfinished: UnfinishedTurnHandler, on_turn_completed: CompletedTurnHandler,
    ) -> list[MessageResponse] | TurnRefusal: ...


class ChildTurns(Protocol):
    async def child_turn_ended(self, db: AsyncSession, session_id: str, *, failed: bool, said: str = "",
                               start_next: bool = True) -> None: ...


class HandoverPool(Protocol):
    async def pool_entries(self, db: AsyncSession, user: User, *, workspace_id: str | None = None,
                           runnable_only: bool = False) -> list[dict[str, Any]]: ...


@dataclass(frozen=True, slots=True)
class SessionHost:
    messages: SessionMessages
    children: ChildTurns
    handovers: HandoverPool
