"""Index small real repositories and declare a contract between them."""

from __future__ import annotations

import uuid
from pathlib import Path

from octryx_code_intelligence import Snapshot

from app.models import CodeRepository, WorkRepositoryProfile
from app.services.code_intelligence.indexing import run_code_index
from app.services.code_intelligence.workspace_graph import load_workspace_graph
from tests.services.code_intelligence.workspace_graph_support import add_repository

CLIENT = (
    "import requests\n\n\ndef load(key):\n"
    '    return requests.get(f"https://service.example/items/{key}")\n'
)
SERVICE = (
    "from fastapi import FastAPI\n\napp = FastAPI()\n\n\n"
    '@app.get("/items/{item_id}")\ndef read(item_id):\n    return item_id\n'
)


async def index_repository(
    db, workspace_id: str, name: str, root: Path, files: dict[str, str], **fields
) -> CodeRepository:
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8")
    repo = await add_repository(db, workspace_id, name, graph_backend="code_graph", **fields)
    repo.repo_root = str(root)
    await db.flush()
    await run_code_index(db, repository_id=repo.id, force=True, trigger="test")
    return repo


async def published_snapshot(db, workspace_id: str, repo: CodeRepository) -> Snapshot:
    graph = await load_workspace_graph(db, workspace_id=workspace_id, repository_ids=[repo.id])
    return graph.loaded[repo.id].snapshot


def declaration(consumer: tuple[str, str], provider: tuple[str, str], **changes) -> dict:
    return {
        "method": "GET",
        "route": "/items/{item_id}",
        "consumer": consumer[0],
        "consumer_revision": consumer[1],
        "consumer_path": "client.py",
        "consumer_line": 5,
        "consumer_operation": "load",
        "provider": provider[0],
        "provider_revision": provider[1],
        "provider_path": "api.py",
        "provider_line": 6,
        "provider_operation": "read",
        **changes,
    }


async def add_profile(db, repo: CodeRepository, user, rows: list, **fields) -> WorkRepositoryProfile:
    values = {"project_id": repo.project_id, "code_repository_id": repo.id, **fields}
    profile = WorkRepositoryProfile(
        id=str(uuid.uuid4()), name=repo.name, created_by=user.id, multi_repo_dependencies_json=rows, **values
    )
    db.add(profile)
    await db.flush()
    return profile


def evidence(snapshot: Snapshot) -> dict[str, list[dict]]:
    return {node["name"]: node["http_contracts"] for node in snapshot.as_dict()["nodes"] if "http_contracts" in node}
