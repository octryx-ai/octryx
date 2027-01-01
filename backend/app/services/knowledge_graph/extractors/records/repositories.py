"""Repository records as repository nodes with their commit authors."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...identity import propose_identity_review
from ...store import resolve_node_by_alias, upsert_edge
from ..named_identity import upsert_repository_node
from .people import ingest_person_from_source

_SERVICE_ACCOUNT_MARKERS = ("jenkins", "pipeline", "bot", "svc-", "service account")


def _is_service_account(name: str) -> bool:
    normalized = str(name or "").lower()
    return any(marker in normalized for marker in _SERVICE_ACCOUNT_MARKERS) or normalized.endswith(" ci")


async def _link_commit_authors(
    db: AsyncSession, *, project_id: str | None, record: dict[str, Any], repository: Any, label: str, source_ref: str
) -> None:
    linked: set[str] = set()
    for person in record.get("source_people") or []:
        if not isinstance(person, dict) or person.get("role") != "commit_author":
            continue
        name = str(person.get("display_name") or person.get("name") or "")
        if _is_service_account(name):
            continue
        node = await ingest_person_from_source(db, project_id=project_id, person=person, source_ref=source_ref)
        if node is None or node.id in linked:
            continue
        linked.add(node.id)
        await upsert_edge(
            db,
            project_id=project_id,
            edge_type="contributed_to",
            source_node_id=node.id,
            target_node_id=repository.id,
            description=f"{node.display_name} commits to {label}",
            source_refs=[source_ref],
        )


async def _relate_same_named_nodes(
    db: AsyncSession, *, project_id: str | None, repository: Any, label: str
) -> None:
    for alias in dict.fromkeys((label, label.split("/")[-1])):
        node = await resolve_node_by_alias(db, project_id=project_id, alias=alias)
        if node is None or node.node_type in ("repository", "person") or node.status != "active":
            continue
        await propose_identity_review(
            db, keep=repository, merge=node, signal="repository_name", confidence=0.5,
            reason=f"A {node.node_type} node and the repository '{label}' share the name '{alias}'.",
        )


async def ingest_repository_record(
    db: AsyncSession,
    *,
    project_id: str | None,
    record: dict[str, Any],
) -> Any | None:
    """Map a repository bronze record into the graph: a repository node and its commit authors (service accounts
    filtered)."""
    label = str(record.get("label") or record.get("repository") or "").strip()
    if not label:
        return None
    source_ref = f"repo:{label}"
    summary = str(record.get("summary") or "").strip()

    repository = await upsert_repository_node(
        db,
        project_id=project_id,
        repository=label,
        description=summary or f"Repository {label}",
        properties={
            "branch": record.get("branch_name"),
            "head_commit": record.get("current_head_commit"),
            "provider": "bitbucket",
        },
        source_refs=[source_ref],
    )
    await _relate_same_named_nodes(db, project_id=project_id, repository=repository, label=label)
    await _link_commit_authors(
        db, project_id=project_id, record=record, repository=repository, label=label, source_ref=source_ref
    )
    return repository
