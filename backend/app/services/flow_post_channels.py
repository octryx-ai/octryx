"""The link between the places flows may post to and the channel config (the bot) that serves them."""

from __future__ import annotations

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import FlowPostTarget
from ..time_utils import utc_now


async def release_channel(db: AsyncSession, channel_config_id: int) -> None:
    # The bot behind these places is gone: they take no more posts, and nothing holds the removed config.
    await db.execute(update(FlowPostTarget).where(FlowPostTarget.channel_config_id == channel_config_id,
                                                  FlowPostTarget.deleted_at.is_(None)).values(deleted_at=utc_now()))
    await db.execute(update(FlowPostTarget).where(FlowPostTarget.channel_config_id == channel_config_id)
                     .values(channel_config_id=None))


__all__ = ["release_channel"]
