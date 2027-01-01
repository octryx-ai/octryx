"""Builders shared by the resource diagnostics tests."""

from __future__ import annotations

import uuid
from pathlib import Path

from app.models import Project
from app.services.code_intelligence import graph_extractor
from app.services.code_intelligence.repository import create_code_repository
from tests.services.code_intelligence.code_intelligence_service_support import _write_repo_fixture


def _reported(
    sql: int = 0, runtime: int = 0, warnings: int = 0, truncated: bool = False, incomplete: bool = False
) -> dict:
    return {
        "unresolved_sql_count": sql,
        "unresolved_runtime_count": runtime,
        "warning_count": warnings,
        "warnings_truncated": truncated,
        "scan_incomplete": incomplete,
    }


def _extract(monkeypatch, tmp_path: Path, *, resources: tuple = (), **graph) -> dict:
    result = {"nodes": [], "edges": [], "unresolved_references": [], "warnings": [], **graph}
    monkeypatch.setattr(graph_extractor, "code_graph", lambda *_args: result)
    return graph_extractor.build_native_code_graph_payload(
        repo_root=tmp_path, snapshot={"graph_resources": list(resources)}
    )


async def _create_repository(db, tmp_path: Path) -> tuple[dict, Path]:
    project = Project(id=str(uuid.uuid4()), name="resource-diagnostics", is_active=True, config={})
    db.add(project)
    await db.commit()
    root = tmp_path / "workspace"
    _write_repo_fixture(root)
    created = await create_code_repository(
        db,
        {
            "project_id": project.id,
            "name": "resource-diagnostics",
            "repo_root": str(root),
            "provider": "local",
            "index_backend": "ripgrep",
            "semantic_backend": "regex",
            "structure_backend": "regex",
            "graph_backend": "code_graph",
        },
    )
    return {"repository_id": created["id"], "project_id": project.id}, root
