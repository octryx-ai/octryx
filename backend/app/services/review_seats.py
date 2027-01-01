"""Whose seat reviews a review bot run: the pull request's author, the commenter, or the people who switched it on."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Project, User, WorkflowRun
from ..models.security.linked_account import UserLinkedAccount
from ..models.security.user import UserProject
from .access_control import get_project_role_for_user
from .review_bot_contracts import CONTEXT_KEY, EXPLAIN_WORKFLOW_KEY, REVIEW_WORKFLOW_KEY

CONFIG_KEY = "pr_review_bot"
SEATS_KEY = "review_seats"
# ``@octryx explain``: the same seats, the commenter instead of the author.
SOURCE_AUTHOR, SOURCE_BROADCAST, SOURCE_COMMENTER = "pr_author", "broadcast", "commenter"
DEFAULT_ON_ROLES = frozenset({"admin", "owner"})
# Linked-account platform per provider, and whether the author is matched by account id or by username.
_AUTHOR_ACCOUNTS = {"github": ("github", "username"), "gitlab": ("gitlab", "username"),
                    "bitbucket_cloud": ("atlassian", "account_id"), "bitbucket": ("bitbucket_server", "username")}


@dataclass(frozen=True, slots=True)
class SeatPerson:
    user: User
    source: str


def is_bot_run(run: WorkflowRun) -> bool:
    return run.workflow_key in (REVIEW_WORKFLOW_KEY, EXPLAIN_WORKFLOW_KEY)


def stored_seats(project: Project | None) -> dict[str, bool]:
    section = dict((project.config or {}).get(CONFIG_KEY) or {}) if project is not None else {}
    seats = section.get(SEATS_KEY)
    return {str(key): bool(value) for key, value in seats.items()} if isinstance(seats, dict) else {}


async def review_seat_on(db: AsyncSession, project_id: str, user_id: str) -> bool:
    role = await get_project_role_for_user(db, user_id, project_id)
    if role is None:
        return False
    stored = stored_seats(await db.get(Project, project_id))
    return stored[user_id] if user_id in stored else role in DEFAULT_ON_ROLES


def _author_account(facts: dict[str, Any]) -> tuple[str, str, str] | None:
    provider = str(facts.get("repository") or "").partition(":")[0]
    if provider == "bitbucket" and facts.get("author_id"):
        provider = "bitbucket_cloud"  # Cloud names its author by Atlassian account id; Server/DC by username
    platform, column = _AUTHOR_ACCOUNTS.get(provider, ("", ""))
    value = str(facts.get("author_id") if column == "account_id" else facts.get("author") or "").strip()
    return (platform, column, value) if platform and value else None


async def linked_users(db: AsyncSession, repository: str, author: str, author_id: str = "") -> list[User]:
    account = _author_account({"repository": repository, "author": author, "author_id": author_id})
    if account is None:
        return []
    platform, column, value = account
    field = getattr(UserLinkedAccount, column)
    match = field == value if column == "account_id" else func.lower(field) == value.lower()
    user_ids = (await db.execute(select(UserLinkedAccount.user_id).where(
        UserLinkedAccount.platform == platform, match))).scalars().all()
    users = [await db.get(User, user_id) for user_id in dict.fromkeys(user_ids)]
    return [user for user in users if user is not None and user.is_active]


async def author_person(db: AsyncSession, run: WorkflowRun) -> User | None:
    if not run.project_id:
        return None
    facts = dict(dict(run.context or {}).get(CONTEXT_KEY) or {})
    asked = dict(facts.get("explain") or {})
    if asked:  # an explain run: the person who asked, never the pull request's author
        facts = {**facts, "author": asked.get("author"), "author_id": asked.get("author_id")}
    for user in await linked_users(db, str(facts.get("repository") or ""), str(facts.get("author") or ""),
                                   str(facts.get("author_id") or "")):
        if await review_seat_on(db, run.project_id, user.id):
            return user
    return None


async def bot_seat_person(db: AsyncSession, run: WorkflowRun) -> SeatPerson | None:
    user = await author_person(db, run)
    source = SOURCE_COMMENTER if run.workflow_key == EXPLAIN_WORKFLOW_KEY else SOURCE_AUTHOR
    return SeatPerson(user, source) if user is not None else None


async def broadcast_people(db: AsyncSession, run: WorkflowRun, *, besides: set[str]) -> list[User]:
    if not run.project_id:
        return []
    user_ids = (await db.execute(select(UserProject.user_id).where(
        UserProject.project_id == run.project_id).order_by(UserProject.user_id))).scalars().all()
    people = []
    for user_id in user_ids:
        if user_id in besides or user_id == run.requested_by:
            continue
        user = await db.get(User, user_id)
        if user is not None and user.is_active and await review_seat_on(db, run.project_id, user.id):
            people.append(user)
    return people


async def bot_seat_phases(db: AsyncSession, run: WorkflowRun) -> list[list[SeatPerson]]:
    author = await author_person(db, run)
    team = await broadcast_people(db, run, besides={author.id} if author is not None else set())
    phases = [[SeatPerson(user, SOURCE_BROADCAST) for user in team]]
    phases.append([SeatPerson(author, SOURCE_AUTHOR)] if author is not None else [])
    return [phase for phase in phases if phase]


__all__ = ["CONFIG_KEY", "SEATS_KEY", "SOURCE_AUTHOR", "SOURCE_BROADCAST", "SOURCE_COMMENTER", "SeatPerson",
           "author_person", "bot_seat_person", "bot_seat_phases", "broadcast_people", "is_bot_run", "linked_users",
           "review_seat_on", "stored_seats"]
