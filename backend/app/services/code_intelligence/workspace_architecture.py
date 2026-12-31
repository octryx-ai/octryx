"""The file dependency map of the authorized repositories of one Workspace, independent of any change."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from typing import Any

from octryx_code_intelligence.architecture import file_id
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.code_intelligence.architecture_files import replace_cut_repositories
from app.services.code_intelligence.contract_inputs import load_declared_contracts
from app.services.code_intelligence.revision_evidence import load_revision_evidence
from app.services.code_intelligence.workspace_graph import load_workspace_graph, workspace_status
from app.services.code_intelligence.workspace_scope import WorkspaceScope
from app.services.code_intelligence.workspace_snapshots import SnapshotLimits


async def get_workspace_architecture(
    db: AsyncSession, *, workspace_id: str, repository_ids: Iterable[str], limits: SnapshotLimits | None = None
) -> dict[str, Any]:
    ids = list(repository_ids)
    declared = await load_declared_contracts(db, workspace_id=workspace_id, repository_ids=ids)
    graph = await load_workspace_graph(
        db, workspace_id=workspace_id, repository_ids=ids, declarations=declared.rows, limits=limits
    )
    projected = await asyncio.to_thread(graph.workspace.architecture)
    files, links, links_cut = await replace_cut_repositories(db, graph, projected, limits)
    evidence = await load_revision_evidence(db, graph.scope)
    links = _with_revision_links(graph.scope, files, links, evidence.links)
    links_cut = links_cut or bool(evidence.limits_reached)
    reached = sorted({*graph.limits_reached, *(["edge_limit"] if links_cut else [])})
    warned = bool(projected["warning_count"] or declared.warnings or graph.contract_warnings)
    status = workspace_status(graph.scope, truncated=bool(reached), warned=warned)
    return {
        "workspace_id": graph.scope.workspace_id,
        # Anything short of a complete, current map is partial. The repository states and the limits say why.
        "status": "ready" if status == "ready" else "partial",
        "limits_reached": reached,
        "repositories": [
            {"id": item.repository_id, "name": item.name, "revision": item.revision, "state": item.state}
            for item in graph.scope.graphs
        ],
        "files": files,
        "links": links,
    }


def _with_revision_links(
    scope: WorkspaceScope, files: list[dict], links: list[dict], evidence: Iterable[dict[str, Any]]
) -> list[dict]:
    # Add an unverified link from each manifest to the files that its pinned commit changed.
    position = {row["id"]: index for index, row in enumerate(files)}
    revisions = {graph.repository_id: graph.revision for graph in scope.published}
    merged = {(row["source"], row["target"]): row for row in links}
    for item in evidence:
        if "related_path" not in item:
            continue
        related = item["related_repository"]
        source = file_id((item["repository"], item["revision"], item["path"]))
        target = file_id((related, revisions[related], item["related_path"]))
        # Limits can leave either file out of the map.
        if source not in position or target not in position:
            continue
        known = merged.get((source, target), {"count": 0, "relations": []})
        merged[source, target] = {
            "source": source,
            "target": target,
            "count": known["count"] or 1,
            "verified": known.get("verified", False),
            "relations": sorted({*known["relations"], item["code"]}),
        }
    return sorted(merged.values(), key=lambda row: (position[row["source"]], position[row["target"]]))


__all__ = ["get_workspace_architecture"]
