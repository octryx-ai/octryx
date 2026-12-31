"""Additional evidence for a change, kept separate from the exact graph traversal."""

from __future__ import annotations

import asyncio
from typing import Any

from octryx_code_intelligence.change_impact import Location
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CodeRepository

from .change_evidence import change_evidence
from .protected_structure import protected_count
from .revision_evidence import revision_links
from .workspace_scope import WorkspaceScope


async def change_insights(db: AsyncSession, scope: WorkspaceScope, wanted: set[Location]) -> list[dict[str, Any]]:
    published = {g.repository_id: g.revision for g in scope.published if g.revision}
    requested = {row for row in wanted if row[0] in published}
    if not requested:
        return []
    links = await revision_links(db, scope) if len(published) > 1 else []
    evidence = await change_evidence(db, scope, requested, links)
    exact = {(repo, path) for repo, rev, path in requested if published[repo] == rev}
    for link in links:
        source = link["repository"], link["path"]
        target = link.get("related_repository"), link.get("related_path")
        if source in exact or target in exact:
            evidence.append(link)
    if exact:
        statement = select(CodeRepository).where(
            CodeRepository.project_id == scope.workspace_id,
            CodeRepository.is_active.is_(True),
            CodeRepository.provider == "knowledge_snapshot",
            CodeRepository.id.in_({repo for repo, _ in exact}),
        )
        repos = {r.id: r for r in await db.scalars(statement)}
        evidence.extend(await asyncio.to_thread(_structures, repos, published, exact))
    # Keep the first item for each fact in a stable order, even across overlapping inputs.
    return list({tuple(sorted(row.items())): row for row in evidence}.values())


def _structures(repos, published, exact):
    rows = []
    for repo, path in sorted(exact):
        if repo not in repos:
            continue
        count = protected_count(repos[repo], published[repo], path)
        if count is not None:
            base = {"repository": repo, "revision": published[repo], "path": path}
            rows.append(dict(base, kind="protected", code="structure_only", count=count))
            rows.append(dict(base, kind="check", code="configuration"))
    return rows
