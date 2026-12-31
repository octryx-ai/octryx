"""What holds ``@octryx`` commands: an emergency stop before every action, start and write; revoked access before a
write."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...metrics.review_bot_metrics import count_trigger
from ...models.runtime.code_intelligence import CodeRepository
from ..data_access.new_work_hold import HELD_CODE, new_work_held
from . import bot_state
from .comment_events import CommentEvent
from .settings import settings_of
from .starter import TRIGGER_COMMAND

logger = logging.getLogger(__name__)
HELD, DENIED = "held", "denied"


def _read_again(record: CodeRepository) -> bool:
    # Only a polled repository lists the comment again; a webhook delivers it once.
    return settings_of(record).on_sync() and bool(bot_state.cursor(record))


async def deferred(db: AsyncSession, record: CodeRepository, user_id: str, event: CommentEvent) -> bool:
    # A new command during a stop stays unclaimed: the first poll after the stop acts on it, once.
    if not _read_again(record) or bot_state.was_handled(record, event.comment_id):
        return False
    if not await new_work_held(db, str(record.project_id), person_id=user_id):
        return False
    logger.info("pr_review_bot.command_deferred repository=%s pr=%s comment=%s reason=%s", event.repository,
                event.pr_id, event.comment_id, HELD_CODE)
    return True


async def _revoked(db: AsyncSession, project_id: str, people: tuple[str, ...], event: CommentEvent) -> str:
    from ..workflow_runs.execution_authority import ACCESS_REVOKED, person_may_act

    for person_id in people:
        if person_id and not await person_may_act(db, person_id, project_id):
            count_trigger(TRIGGER_COMMAND, event.provider, "reply_denied", ACCESS_REVOKED)
            logger.warning("pr_review_bot.reply_denied repository=%s pr=%s comment=%s reason=%s", event.repository,
                           event.pr_id, event.comment_id, ACCESS_REVOKED)
            return ACCESS_REVOKED
    return ""


async def suppressed(db: AsyncSession, record: CodeRepository, user_id: str, event: CommentEvent,
                     person_id: str = "") -> dict[str, Any] | None:
    # The answer in place of a write that a stop holds or revoked access forbids (the bot's, or that of the person
    # whose command it answers); ``None``: send now, with no database connection held.
    revoked = await _revoked(db, str(record.project_id), (user_id, person_id), event)
    if revoked:
        return {"status": DENIED, "code": revoked}
    if await new_work_held(db, str(record.project_id), person_id=user_id):
        count_trigger(TRIGGER_COMMAND, event.provider, "reply_held", HELD_CODE)
        logger.warning("pr_review_bot.reply_held repository=%s pr=%s comment=%s reason=%s", event.repository,
                       event.pr_id, event.comment_id, HELD_CODE)
        return {"status": HELD, "code": HELD_CODE}
    await db.commit()
    return None


def was_held(answer: Any) -> bool:
    return isinstance(answer, dict) and answer.get("status") == HELD and answer.get("code") == HELD_CODE


def was_denied(answer: Any) -> bool:
    return isinstance(answer, dict) and answer.get("status") == DENIED


async def start_held(db: AsyncSession, project_id: str, user_id: str, event: CommentEvent, name: str) -> bool:
    # Read right before a command starts something: a run start does not look at the stop itself.
    if not await new_work_held(db, project_id, person_id=user_id):
        return False
    count_trigger(TRIGGER_COMMAND, event.provider, "command_held", HELD_CODE)
    logger.warning("pr_review_bot.command_held repository=%s pr=%s comment=%s command=%s reason=%s", event.repository,
                   event.pr_id, event.comment_id, name, HELD_CODE)
    return True


async def reopen(db: AsyncSession, record: CodeRepository, event: CommentEvent) -> None:
    # Nothing was started or sent for this command: the poll may act on it after the stop.
    if _read_again(record):
        bot_state.forget(record, event.comment_id)
        await db.commit()


__all__ = ["DENIED", "HELD", "deferred", "reopen", "start_held", "suppressed", "was_denied", "was_held"]
