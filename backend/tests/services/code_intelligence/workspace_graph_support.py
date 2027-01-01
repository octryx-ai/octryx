"""Seed published code graphs for the Workspace graph tests."""

from __future__ import annotations

import uuid

from app.models import (
    CodeGraphEdge,
    CodeGraphNode,
    CodeGraphRepository,
    CodeGraphRun,
    CodeRepository,
    Project,
)


def _id() -> str:
    return str(uuid.uuid4())


async def add_workspace(db) -> str:
    project = Project(id=_id(), name=f"workspace-{uuid.uuid4().hex[:8]}", config={}, is_active=True)
    db.add(project)
    await db.flush()
    return project.id


async def add_repository(db, workspace_id: str, name: str, **fields) -> CodeRepository:
    repo = CodeRepository(
        id=_id(),
        project_id=workspace_id,
        name=name,
        repo_root=f"/nonexistent/{name}",
        config_json=fields.pop("config_json", {"operation_policy": {"read": True}}),
        **fields,
    )
    db.add(repo)
    await db.flush()
    return repo


async def add_graph(db, repo, nodes: dict[str, dict], edges=(), *, revision: str | None = "rev-1", **run_fields):
    graph_repo = CodeGraphRepository(id=_id(), code_repository_id=repo.id, staleness_state="fresh")
    run = CodeGraphRun(
        id=_id(),
        graph_repository_id=graph_repo.id,
        code_repository_id=repo.id,
        commit_hash=revision,
        node_count=len(nodes),
        edge_count=len(edges),
        run_metadata={"resource_diagnostics": {"scan_incomplete": False}},
        **{"status": "ready", **run_fields},
    )
    graph_repo.latest_run_id = run.id
    db.add(graph_repo)
    await db.flush()
    db.add(run)
    await db.flush()
    scope = {"run_id": run.id, "graph_repository_id": graph_repo.id}
    ids = {key: _id() for key in nodes}
    for key, fields in nodes.items():
        values = {"external_id": key, "node_type": "function", "name": key, "path": f"src/{key}.py",
                  "line_start": 1, "line_end": 9, **fields}
        db.add(CodeGraphNode(id=ids[key], **scope, **values))
    await db.flush()
    for source, target, relation in edges:
        db.add(CodeGraphEdge(id=_id(), **scope, source_node_id=ids[source], target_node_id=ids[target],
                             relation=relation, edge_metadata={"line": 2}))
    await db.flush()
    return graph_repo, run, ids
