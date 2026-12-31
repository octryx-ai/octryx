"""Identity of entities a source names without an identifier: same Workspace, same type, same name."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import KnowledgeGraphAlias, KnowledgeGraphNode
from ..identity import current_node
from ..store import normalize_alias, resolve_node_by_alias, upsert_node
from .common import slugify

_REPOSITORY = "repository"


def _in_project(project_id: str | None):
    column = KnowledgeGraphNode.project_id
    return column.is_(None) if project_id is None else column == project_id


async def _node_by_key(
    db: AsyncSession, project_id: str | None, node_type: str, node_key: str
) -> KnowledgeGraphNode | None:
    stmt = select(KnowledgeGraphNode).where(
        _in_project(project_id), KnowledgeGraphNode.node_type == node_type, KnowledgeGraphNode.node_key == node_key
    )
    # A node linked into another one is written through the node that represents it now.
    return await current_node(db, (await db.execute(stmt)).scalars().first())


async def upsert_named_node(
    db: AsyncSession, *, project_id: str | None, node_type: str, name: str, **fields: Any
) -> KnowledgeGraphNode:
    node = await resolve_node_by_alias(db, project_id=project_id, alias=name)
    if node is None or node.node_type != node_type or node.status != "active":
        node = await _node_by_key(db, project_id, node_type, slugify(name))
    return await upsert_node(
        db,
        project_id=project_id,
        node_type=node.node_type if node is not None else node_type,
        node_key=node.node_key if node is not None else slugify(name),
        display_name=name,
        resolve_by_alias=False,
        **fields,
    )


async def _repository_by_short_name(
    db: AsyncSession, project_id: str | None, label: str, slug: str
) -> KnowledgeGraphNode | None:
    node = await resolve_node_by_alias(db, project_id=project_id, alias=slug)
    if node is None or node.node_type != _REPOSITORY or node.status != "active":
        return None
    if "/" in label:
        aliases = await db.execute(
            select(KnowledgeGraphAlias.normalized_alias).where(KnowledgeGraphAlias.node_id == node.id)
        )
        qualified = {value for value in aliases.scalars().all() if value.endswith(f"/{slug}")}
        return None if qualified else node
    name = func.lower(KnowledgeGraphNode.display_name)
    known = await db.execute(
        select(func.count()).select_from(KnowledgeGraphNode).where(
            _in_project(project_id), KnowledgeGraphNode.node_type == _REPOSITORY,
            KnowledgeGraphNode.status == "active",
            or_(name == slug, name.endswith(f"/{slug}", autoescape=True)),
        )
    )
    return node if int(known.scalar_one()) <= 1 else None


async def upsert_repository_node(
    db: AsyncSession, *, project_id: str | None, repository: str, **fields: Any
) -> KnowledgeGraphNode:
    label = normalize_alias(repository)
    slug = label.split("/")[-1]
    node = await resolve_node_by_alias(db, project_id=project_id, alias=label) if "/" in label else None
    if node is None or node.node_type != _REPOSITORY or node.status != "active":
        node = await _node_by_key(db, project_id, _REPOSITORY, slugify(f"repo-{repository}"))
    if node is None:
        node = await _repository_by_short_name(db, project_id, label, slug)
    return await upsert_node(
        db,
        project_id=project_id,
        node_type=node.node_type if node is not None else _REPOSITORY,
        node_key=node.node_key if node is not None else slugify(f"repo-{repository}"),
        display_name=repository,
        aliases=[repository, repository.split("/")[-1]],
        resolve_by_alias=False,
        **fields,
    )
