"""Switching a person's review seat on or off; whose seat reviews is decided in ``review_seats``."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ...models import Project, User
from ...models.security.linked_account import UserLinkedAccount
from ..linked_accounts.contract import PLATFORMS
from ..review_bot_contracts import EXPLAIN_WORKFLOW_KEY as EXPLAIN_KEY
from ..review_seats import (
    CONFIG_KEY,
    DEFAULT_ON_ROLES,
    SEATS_KEY,
    SOURCE_AUTHOR,
    SOURCE_BROADCAST,
    SOURCE_COMMENTER,
    SeatPerson,
    author_person,
    bot_seat_person,
    bot_seat_phases,
    broadcast_people,
    is_bot_run,
    linked_users,
    review_seat_on,
    stored_seats,
)


async def set_review_seat(db: AsyncSession, project: Project, user_id: str, enabled: bool) -> None:
    config = dict(project.config or {})
    section = dict(config.get(CONFIG_KEY) or {})
    section[SEATS_KEY] = {**stored_seats(project), user_id: bool(enabled)}
    project.config = {**config, CONFIG_KEY: section}
    flag_modified(project, "config")


async def seat_login(db: AsyncSession, user_id: str, repository: str) -> str:
    provider = repository.partition(":")[0]
    offered = [spec for spec in PLATFORMS.values() if provider and spec.scm_provider == provider]
    for platform in [spec.key for spec in sorted(offered, key=lambda spec: spec.scm_cloud)]:  # self-hosted first
        row = (await db.execute(select(UserLinkedAccount).where(
            UserLinkedAccount.user_id == user_id, UserLinkedAccount.platform == platform))).scalar_one_or_none()
        if row is not None and (row.username or row.display_name):
            return str(row.username or row.display_name)
    user = await db.get(User, user_id)
    return str(user.display_name or user.username) if user is not None else ""


__all__ = ["CONFIG_KEY", "DEFAULT_ON_ROLES", "EXPLAIN_KEY", "SEATS_KEY", "SOURCE_AUTHOR", "SOURCE_BROADCAST",
           "SOURCE_COMMENTER", "SeatPerson", "author_person", "bot_seat_person", "bot_seat_phases",
           "broadcast_people", "is_bot_run", "linked_users", "review_seat_on", "seat_login", "set_review_seat",
           "stored_seats"]
