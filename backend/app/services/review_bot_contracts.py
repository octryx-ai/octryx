"""What a review bot run records and which repository record it belongs to, for the bot and for readers of its runs."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.runtime.code_intelligence import CodeRepository
from .repository_identity import PROVIDERS, SNAPSHOT_PROVIDER, record_path

ACCOUNT_TYPE_REVIEW_BOT = "review_bot_service"
# The run context's entry with the pull request's facts.
CONTEXT_KEY = "pr_review"
REVIEW_WORKFLOW_KEY, EXPLAIN_WORKFLOW_KEY = "pr-review-bot", "pr-review-explain"
SETTINGS_CHANGED_ACTION = "pr_review_bot.settings_changed"
TRIGGER_OFF = "off"
# Providers the bot posts on (GitHub, Bitbucket and GitLab).
BOT_PROVIDERS = ("github", "gitlab", "bitbucket")


def repository_of(record: CodeRepository) -> str:
    provider = str(record.provider or "").lower()
    if provider == SNAPSHOT_PROVIDER:
        provider = str(record.name or "").strip("/").partition("/")[0].lower()
    path = record_path(record.name)
    if provider not in BOT_PROVIDERS or provider not in PROVIDERS or "/" not in path:
        return ""
    return f"{provider}:{path}"


async def workspace_repositories(db: AsyncSession, project_id: str) -> list[CodeRepository]:
    return list((await db.execute(select(CodeRepository).where(
        CodeRepository.project_id == project_id, CodeRepository.is_active.is_(True),
    ).order_by(CodeRepository.name))).scalars().all())


async def repository_record(db: AsyncSession, project_id: str, repository: str) -> CodeRepository | None:
    wanted = repository.strip().lower()
    matches = [row for row in await workspace_repositories(db, project_id) if repository_of(row).lower() == wanted]
    return next((row for row in matches if row.provider != SNAPSHOT_PROVIDER), matches[0] if matches else None)


__all__ = ["ACCOUNT_TYPE_REVIEW_BOT", "BOT_PROVIDERS", "CONTEXT_KEY", "EXPLAIN_WORKFLOW_KEY", "REVIEW_WORKFLOW_KEY",
           "SETTINGS_CHANGED_ACTION", "TRIGGER_OFF", "repository_of", "repository_record", "workspace_repositories"]
