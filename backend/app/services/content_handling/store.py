"""A Workspace's stored content handling, read into the plan every enforcement point resolves against."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkspaceContentGovernance, WorkspaceContentHandling, WorkspaceContentNer
from ..content_contract.detectors import NER_MODELS
from ..content_contract.handling import (
    ACTIONS,
    ContentHandlingScopeMissingError,
    ContentHandlingUnavailableError,
    HandlingScope,
    PlatformScope,
)
from .plan import KIND_IDS, HandlingPlan, plan_for, shipped_plan


async def workspace_settings(db: AsyncSession, workspace_id: str | None) -> dict[str, str]:
    if not workspace_id:
        return {}
    rows = (await db.execute(select(WorkspaceContentHandling).where(
        WorkspaceContentHandling.workspace_id == workspace_id))).scalars()
    return {row.kind: row.action for row in rows if row.kind in KIND_IDS and row.action in ACTIONS}


async def governance_alias(db: AsyncSession, workspace_id: str | None) -> str | None:
    if not workspace_id:
        return None
    return (await db.execute(select(WorkspaceContentGovernance.governance_alias).where(
        WorkspaceContentGovernance.workspace_id == workspace_id))).scalar_one_or_none()


def parse_languages(stored: str | None) -> tuple[str, ...]:
    chosen: list[str] = []
    for code in (stored or "").split(","):
        if code in NER_MODELS and code not in chosen:
            chosen.append(code)
    return tuple(chosen)


async def ner_languages(db: AsyncSession, workspace_id: str | None) -> tuple[str, ...]:
    if not workspace_id:
        return ()
    return parse_languages((await db.execute(select(WorkspaceContentNer.languages).where(
        WorkspaceContentNer.workspace_id == workspace_id))).scalar_one_or_none())


async def content_handling(db: AsyncSession, workspace_id: str | None, surface: str) -> HandlingPlan:
    return plan_for(await workspace_settings(db, workspace_id), surface, await governance_alias(db, workspace_id),
                    await ner_languages(db, workspace_id))


async def content_handling_isolated(scope: HandlingScope, surface: str) -> HandlingPlan:
    if isinstance(scope, PlatformScope):
        return shipped_plan(surface)
    if not isinstance(scope, str) or not scope.strip():
        raise ContentHandlingScopeMissingError(surface)
    workspace_id = scope
    from ...db import core as db_core

    try:
        async with db_core.async_session_factory() as session:
            return await content_handling(session, workspace_id, surface)
    except Exception as exc:  # noqa: BLE001 - an unread setting refuses; it is never replaced by a default
        raise ContentHandlingUnavailableError(workspace_id) from exc


__all__ = [
    "content_handling",
    "content_handling_isolated",
    "governance_alias",
    "ner_languages",
    "parse_languages",
    "workspace_settings",
]
