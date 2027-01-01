"""The skills a Workspace selected, stored as capability bindings (one per skill)."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import CapabilityType, Project, Skill, SkillVersion, WorkspaceCapabilityBinding
from ...models.runtime.governed_revision import REVISION_STATE_PUBLISHED

KIND_SKILL_BINDING = "skill"


async def published_versions(db: AsyncSession, skill_ids: list[str]) -> dict[str, SkillVersion]:
    if not skill_ids:
        return {}
    rows = await db.execute(
        select(SkillVersion).where(SkillVersion.skill_id.in_(skill_ids), SkillVersion.state == REVISION_STATE_PUBLISHED)
    )
    return {row.skill_id: row for row in rows.scalars()}


def published_description(published: SkillVersion | None) -> str:
    return str(((published.frontmatter if published is not None else None) or {}).get("description") or "")


async def load_skill_bindings(db: AsyncSession, *, project_id: str) -> list[WorkspaceCapabilityBinding]:
    result = await db.execute(
        select(WorkspaceCapabilityBinding).where(
            WorkspaceCapabilityBinding.workspace_id == project_id,
            WorkspaceCapabilityBinding.capability_kind == KIND_SKILL_BINDING,
        )
    )
    return list(result.scalars().all())


async def _ensure_capability_type(db: AsyncSession, skill: Skill, published: SkillVersion | None) -> CapabilityType:
    key = f"skill:{skill.id}"
    lifecycle_status = "active" if published is not None else "draft"
    existing = (
        await db.execute(
            select(CapabilityType).where(CapabilityType.kind == KIND_SKILL_BINDING, CapabilityType.key == key))
    ).scalar_one_or_none()
    if existing is not None:
        existing.name = skill.name
        existing.description = published_description(published)
        existing.lifecycle_status = lifecycle_status
        existing.is_active = published is not None
        return existing
    capability_type = CapabilityType(
        id=str(uuid.uuid4()),
        kind=KIND_SKILL_BINDING,
        key=key,
        name=skill.name,
        description=published_description(published),
        lifecycle_status=lifecycle_status,
        is_active=published is not None,
        contract={"source": skill.source, "category": skill.category},
    )
    db.add(capability_type)
    return capability_type


async def replace_skill_bindings(db: AsyncSession, *, project: Project, selected_skills: list[Skill]) -> None:
    existing_by_key = {
        binding.binding_key: binding for binding in await load_skill_bindings(db, project_id=project.id)
    }
    selected_keys = {f"skill:{skill.id}" for skill in selected_skills}
    for binding in existing_by_key.values():
        if binding.binding_key not in selected_keys:
            binding.is_enabled = False
            binding.binding_status = "hidden"

    published = await published_versions(db, [skill.id for skill in selected_skills])
    for skill in selected_skills:
        capability_type = await _ensure_capability_type(db, skill, published.get(skill.id))
        binding_key = f"skill:{skill.id}"
        binding = existing_by_key.get(binding_key)
        if binding is None:
            binding = WorkspaceCapabilityBinding(
                id=str(uuid.uuid4()),
                workspace_id=project.id,
                capability_type_id=capability_type.id,
                capability_kind=KIND_SKILL_BINDING,
                binding_key=binding_key,
            )
            db.add(binding)
        binding.capability_type = capability_type
        binding.display_name = skill.name
        binding.binding_status = "active"
        binding.is_enabled = True
        binding.source_entity_type = "skill"
        binding.source_entity_id = skill.id


__all__ = ["load_skill_bindings", "published_description", "published_versions", "replace_skill_bindings"]
