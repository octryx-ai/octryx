"""The agents the composer offers in a Workspace, grouped by catalog category."""

from __future__ import annotations

from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ...models import AgentDefinition, Project, User
from ...services.agent_catalog_policy import (
    AGENT_CATALOG_CATEGORY_DEFINITIONS,
    agent_catalog_group_payload,
    agent_catalog_priority_score,
    classify_agent_catalog_entry,
    serialize_chat_agent_option,
)
from ...services.agent_visibility import visible_agent_clause

__all__ = ["list_chat_agent_catalog"]

# One categorized catalog entry: agent, category id, category name, is core, priority score.
_CatalogEntry = tuple[AgentDefinition, str, str, bool, int]


async def _load_agent_preferences(db: AsyncSession, project_id: str | None) -> dict[str, Any]:
    project = (
        (await db.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none() if project_id else None
    )
    config = project.config if project and isinstance(project.config, dict) else {}
    preferences = config.get("project_agent_preferences")
    return preferences if isinstance(preferences, dict) else {}


def _preference_status(preferences: dict[str, Any], key: str) -> str:
    return str(((preferences.get(key) or {}).get("status")) or "").strip().lower()


def _agent_rank(agent: AgentDefinition) -> tuple[int, float]:
    created_at = getattr(agent, "created_at", None)
    timestamp = created_at.timestamp() if created_at is not None else 0.0
    return (len(list(getattr(agent, "steps", []) or [])), timestamp)


async def _load_deduped_chat_agents(
    db: AsyncSession, *, user: User, project_id: str | None
) -> list[AgentDefinition]:
    agent_query = (
        select(AgentDefinition)
        .options(selectinload(AgentDefinition.steps), selectinload(AgentDefinition.group))
        .where(
            await visible_agent_clause(db, user.id),
            AgentDefinition.is_active.is_(True),
            # The composer offers exactly the chat-selectable agents (Assistant, Engineer).
            AgentDefinition.chat_selectable.is_(True),
        )
    )
    if project_id:
        agent_query = agent_query.where(
            or_(AgentDefinition.project_id == project_id, AgentDefinition.project_id.is_(None))
        )
    rows = (await db.execute(agent_query)).scalars().all()

    deduped: dict[tuple[str, str, str | None], AgentDefinition] = {}
    for agent in rows:
        key = (
            str(agent.name or "").strip().lower(),
            str(agent.agent_type or "").strip().lower(),
            str(agent.project_id or "").strip() or None,
        )
        current = deduped.get(key)
        if current is None or _agent_rank(agent) > _agent_rank(current):
            deduped[key] = agent
    return sorted(deduped.values(), key=lambda item: (str(item.project_id or ""), item.name.lower()))


def _categorize_agents(
    agents: list[AgentDefinition], *, agent_preferences: dict[str, Any]
) -> dict[str, list[_CatalogEntry]]:
    categorized_agents: dict[str, list[_CatalogEntry]] = {}
    for agent in agents:
        category_id, category_name, is_core = classify_agent_catalog_entry(agent=agent)
        priority_score = agent_catalog_priority_score(agent=agent, category_id=category_id)
        status = _preference_status(agent_preferences, agent.id)
        if status == "hidden":
            continue
        if status == "primary":
            priority_score += 100
        categorized_agents.setdefault(category_id, []).append(
            (agent, category_id, category_name, is_core, priority_score)
        )
    return categorized_agents


def _serialize_agent_options(categorized_agents: dict[str, list[_CatalogEntry]]) -> list[dict[str, Any]]:
    options: list[dict[str, Any]] = []
    for category_id, items in categorized_agents.items():
        ranked = sorted(items, key=lambda item: (-item[4], str(item[0].name or "").lower()))
        primary_agent_id = ranked[0][0].id if ranked and category_id != "specialized" else ""
        for agent, _, category_name, is_core, _priority_score in ranked:
            options.append(
                serialize_chat_agent_option(
                    agent=agent,
                    category_id=category_id,
                    category_name=category_name,
                    is_core=is_core,
                    is_primary=bool(primary_agent_id and agent.id == primary_agent_id),
                )
            )
    options.sort(
        key=lambda item: (
            str(item.get("groupName") or ""),
            0 if item.get("isPrimary") else 1,
            str(item.get("name") or "").lower(),
        )
    )
    return options


async def list_chat_agent_catalog(
    db: AsyncSession,
    *,
    user: User,
    project_id: str | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    agent_preferences = await _load_agent_preferences(db, project_id)
    agents = await _load_deduped_chat_agents(db, user=user, project_id=project_id)
    categorized_agents = _categorize_agents(agents, agent_preferences=agent_preferences)
    groups = [
        agent_catalog_group_payload(category_id, category_name, agent_count=len(categorized_agents[category_id]))
        for category_id, category_name in AGENT_CATALOG_CATEGORY_DEFINITIONS
        if category_id in categorized_agents
    ]
    return _serialize_agent_options(categorized_agents), groups
