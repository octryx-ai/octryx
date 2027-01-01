"""Erasing a person's team facts: every key their identifiers could have been counted under, as assignee or as
requester, in every source a Workspace can have; each Workspace's salt is read once."""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import User, UserIdentity, UserLinkedAccount, WorkItem
from ...models.runtime.team_facts import TeamFactDaily, TeamFactSalt
from ..secure_work.intake.registry import declared_source_types
from ..team_facts.store import customer_key_of, person_key_of

# Event sources no intake adapter registers: a service desk on the same site, and Octryx's own items.
EVENT_ONLY_SOURCES = ("jsm", "octryx")


async def _sources(db: AsyncSession, workspace_id: str) -> list[str]:
    seen = (await db.execute(select(WorkItem.source_type).where(WorkItem.project_id == workspace_id)
                             .distinct())).scalars().all()
    return sorted(set(EVENT_ONLY_SOURCES) | set(declared_source_types()) | {str(name) for name in seen if name})


async def erase_person_facts(db: AsyncSession, workspace_id: str, identifiers: list[Any]) -> int:
    values = sorted({str(value).strip() for value in identifiers if str(value or "").strip()})
    salt = await db.get(TeamFactSalt, workspace_id)
    if not values or salt is None:
        return 0
    secret = bytes.fromhex(salt.salt)
    keys = {key for source in await _sources(db, workspace_id) for value in values for key in (
        person_key_of(secret, source, display=value), person_key_of(secret, source, stable_id=value),
        customer_key_of(secret, source, requester=value))}
    erased = await db.execute(delete(TeamFactDaily).where(TeamFactDaily.project_id == workspace_id,
                                                          TeamFactDaily.subject_key.in_(sorted(keys))))
    return int(erased.rowcount or 0)


async def erase_user_facts(db: AsyncSession, user: User) -> int:
    # A tracker keeps a person under the account linked to them (a stable account ID), not their sign-in.
    identities = (await db.execute(select(UserIdentity).where(UserIdentity.user_id == user.id))).scalars().all()
    accounts = (await db.execute(select(UserLinkedAccount).where(UserLinkedAccount.user_id == user.id))).scalars().all()
    identifiers = [user.email, user.username, user.display_name,
                   *(value for identity in identities
                     for value in (identity.subject, identity.external_email, identity.external_username)),
                   *(value for account in accounts
                     for value in (account.account_id, account.username, account.display_name))]
    workspaces = (await db.execute(select(TeamFactSalt.project_id))).scalars().all()
    return sum([await erase_person_facts(db, workspace_id, identifiers) for workspace_id in workspaces])


__all__ = ["erase_person_facts", "erase_user_facts"]
