"""Usage of a Work Plan answer that was billed but refused, so no plan row or generation audit row carries it."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from ....agent.runtime.usage_session import ledger_session
from ....finish_write import finish_write
from ....models import User, WorkItem
from .llm_work_plan_evidence import _llm_usage_summary
from .plan_records import _audit_log

logger = logging.getLogger(__name__)

AUDIT_ACTION = "secure_work.llm_work_plan_refused"


async def record_refused_answer(
    db: AsyncSession, *, item: WorkItem, current_user: User, response: dict[str, Any], runtime: dict[str, Any]
) -> None:
    async def persist() -> None:
        # The refusal rolls the caller's transaction back, and the spent usage must not go with it.
        async with ledger_session(db) as ledger:
            usage = await _llm_usage_summary(ledger, response=response, runtime=runtime)
            if not (usage["tokens_in"] or usage["tokens_out"]):
                return
            ledger.add(_audit_log(current_user, item, AUDIT_ACTION, {
                "attempt_id": response.get("attempt_id"),
                "runtime_target_id": runtime.get("target_id"),
                "model": usage["model"],
                "usage": usage,
            }))
            await ledger.commit()

    try:
        await finish_write(persist())
    except SQLAlchemyError:  # the refusal being raised must not be replaced
        logger.exception("work_plan_refused_answer_unrecorded work_item=%s", item.id)


__all__ = ["AUDIT_ACTION", "record_refused_answer"]
