"""Records behind the pack-version review: the loaded version, its build runs and its assignments."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ....models import (
    EngineeringKnowledgePackAssignment,
    EngineeringKnowledgePackBuildRun,
    EngineeringKnowledgePackVersion,
)
from ....time_utils import utc_now


async def _get_pack_version(
    db: AsyncSession, *, version_id: str, for_decision: bool = False
) -> EngineeringKnowledgePackVersion:
    statement = (
        select(EngineeringKnowledgePackVersion)
        .options(
            selectinload(EngineeringKnowledgePackVersion.pack),
            selectinload(EngineeringKnowledgePackVersion.sources),
            selectinload(EngineeringKnowledgePackVersion.items),
            selectinload(EngineeringKnowledgePackVersion.assignments),
        )
        .where(EngineeringKnowledgePackVersion.id == version_id)
        .execution_options(populate_existing=True)
    )
    if for_decision:
        # The same row lock a draft change takes: a decision never overlaps an edit, a submission or another decision.
        statement = statement.with_for_update()
    version = (await db.execute(statement)).scalar_one_or_none()
    if version is None:
        raise HTTPException(status_code=404, detail="Engineering Knowledge Pack version not found")
    return version


async def _mark_build_runs_reviewed(
    db: AsyncSession,
    *,
    version_id: str,
    status: str,
    publish_decision: str,
    approval_status: str,
) -> None:
    runs = (
        await db.execute(
            select(EngineeringKnowledgePackBuildRun).where(EngineeringKnowledgePackBuildRun.pack_version_id == version_id)
        )
    ).scalars()
    for run in runs:
        run.status = status
        run.publish_decision = publish_decision
        run.approval_status = approval_status
        run.completed_at = run.completed_at or utc_now()
    await db.flush()


async def _find_assignment(
    db: AsyncSession,
    *,
    version_id: str,
    scope_type: str,
    scope_id: str | None,
    workspace_id: str | None,
    repository_id: str | None,
    stack_key: str,
) -> EngineeringKnowledgePackAssignment | None:
    stmt = select(EngineeringKnowledgePackAssignment).where(
        EngineeringKnowledgePackAssignment.pack_version_id == version_id,
        EngineeringKnowledgePackAssignment.scope_type == scope_type,
        EngineeringKnowledgePackAssignment.stack_key == stack_key,
    )
    stmt = stmt.where(
        EngineeringKnowledgePackAssignment.scope_id == scope_id
        if scope_id
        else EngineeringKnowledgePackAssignment.scope_id.is_(None)
    )
    stmt = stmt.where(
        EngineeringKnowledgePackAssignment.workspace_id == workspace_id
        if workspace_id
        else EngineeringKnowledgePackAssignment.workspace_id.is_(None)
    )
    stmt = stmt.where(
        EngineeringKnowledgePackAssignment.repository_id == repository_id
        if repository_id
        else EngineeringKnowledgePackAssignment.repository_id.is_(None)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def _deactivate_overlapping_assignments(
    db: AsyncSession,
    *,
    keep_assignment: EngineeringKnowledgePackAssignment,
) -> None:
    await db.flush()
    stmt = select(EngineeringKnowledgePackAssignment).where(
        EngineeringKnowledgePackAssignment.id != keep_assignment.id,
        EngineeringKnowledgePackAssignment.scope_type == keep_assignment.scope_type,
        EngineeringKnowledgePackAssignment.stack_key == keep_assignment.stack_key,
        EngineeringKnowledgePackAssignment.assignment_status == "active",
    )
    stmt = stmt.where(
        EngineeringKnowledgePackAssignment.scope_id == keep_assignment.scope_id
        if keep_assignment.scope_id
        else EngineeringKnowledgePackAssignment.scope_id.is_(None)
    )
    stmt = stmt.where(
        EngineeringKnowledgePackAssignment.workspace_id == keep_assignment.workspace_id
        if keep_assignment.workspace_id
        else EngineeringKnowledgePackAssignment.workspace_id.is_(None)
    )
    stmt = stmt.where(
        EngineeringKnowledgePackAssignment.repository_id == keep_assignment.repository_id
        if keep_assignment.repository_id
        else EngineeringKnowledgePackAssignment.repository_id.is_(None)
    )
    overlaps = (await db.execute(stmt)).scalars().all()
    for overlap in overlaps:
        overlap.assignment_status = "inactive"
    await db.flush()
