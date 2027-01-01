"""Usage rows of attempts the provider may have charged although the run got no usable answer."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from ...finish_write import finish_write
from ...models import UsageEvent
from ..model_dispatch.turn import ModelTurn
from .context import ExecutionContext
from .ledger_write import commit_to_ledger
from .model_failover import AliasChain

logger = logging.getLogger(__name__)

#: Tokens and cost were never reported: the zero is unknown, not free (``observability.cost_states``: unpriced).
COST_STATUS_UNKNOWN = "cost_unknown"
_NOT_CHARGED = "not_served"


class CallAttempts:

    def __init__(self, turn: ModelTurn) -> None:
        self._turn = turn
        self._earlier = frozenset({*turn.settlements, turn.attempt_id})
        #: ``RuntimeFallbackError.billed_answer`` of a refused answer: its cost is known, unlike the others'.
        self.billed_answer: dict[str, Any] | None = None

    def possibly_charged(self) -> list[str]:
        # A cancelled attempt is still open here; an attempt of the turn's owner is not this call's to settle.
        if self._turn.attempt_id not in self._earlier:
            self._turn.finish()
        return [attempt_id for attempt_id, state in self._turn.settlements.items()
                if attempt_id not in self._earlier and state != _NOT_CHARGED]


def _provider_name(chain: AliasChain) -> str | None:
    # The turn does not say which target of the alias was reached, so several providers stay unnamed.
    names = {str(runtime.get("provider_name") or "") for runtime in chain.runtimes}
    return names.pop() or None if len(names) == 1 else None


async def record_unanswered_attempts(
    db: AsyncSession, attempt_ids: list[str], *, context: ExecutionContext, chain: AliasChain, dispatch_owner: str
) -> None:
    if not attempt_ids:
        return

    async def add_rows(ledger: AsyncSession) -> None:
        ledger.add_all([
            UsageEvent(
                id=attempt_id, session_id=context.session_id, user_id=context.user_id,
                provider=_provider_name(chain), model=chain.alias, tokens_in=0, tokens_out=0, cost=Decimal("0"),
                cost_status=COST_STATUS_UNKNOWN, dispatch_owner=dispatch_owner,
            )
            for attempt_id in attempt_ids
        ])

    try:
        await commit_to_ledger(db, add_rows)
    except SQLAlchemyError:
        # The caller is already raising the call's own failure or cancellation, which must not be replaced.
        logger.exception("governed_model_attempt_unrecorded owner=%s attempts=%s", dispatch_owner,
                         ",".join(attempt_ids))


async def settle_unanswered_attempts(
    db: AsyncSession, attempts: CallAttempts, *,
    account_refused: Callable[[dict[str, Any] | None], Awaitable[str | None]],
    context: ExecutionContext, chain: AliasChain, dispatch_owner: str,
) -> None:
    # Bill the refused answer and record every other possible charge; a cancellation is raised after both.
    charged = attempts.possibly_charged()

    async def settle() -> None:
        billed_id = await account_refused(attempts.billed_answer)
        await record_unanswered_attempts(db, [item for item in charged if item != billed_id], context=context,
                                         chain=chain, dispatch_owner=dispatch_owner)

    await finish_write(settle())


__all__ = ["COST_STATUS_UNKNOWN", "CallAttempts", "record_unanswered_attempts", "settle_unanswered_attempts"]
