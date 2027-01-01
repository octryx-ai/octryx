"""A route the index run could not prove from the whole repository is never verified from one of its files."""

from __future__ import annotations

import pytest

from app.services.code_intelligence.workspace_graph import load_workspace_graph
from tests.services.code_intelligence.contract_inputs_support import (
    CLIENT,
    SERVICE,
    declaration,
    index_repository,
    published_snapshot,
)
from tests.services.code_intelligence.workspace_graph_support import add_workspace

MOUNT = """from fastapi import FastAPI
from api import app as sub
main = FastAPI()
main.mount("/x", sub)
"""
OVERSIZED = "#" * 512_001


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("extra", "links", "codes"),
    [
        ({}, 1, []),
        ({"main.py": MOUNT}, 0, ["path_incomplete"]),
        ({"large.py": OVERSIZED}, 0, ["path_incomplete"]),
        ({"main.py": MOUNT, "large.py": OVERSIZED}, 0, ["path_incomplete"]),
    ],
    ids=["proven", "mounted_elsewhere", "scan_incomplete", "both"],
)
async def test_only_a_route_proven_by_the_index_run_is_linked(db, tmp_path, extra, links, codes):
    workspace = await add_workspace(db)
    web = await index_repository(db, workspace, "web", tmp_path / "web", {"client.py": CLIENT})
    api = await index_repository(db, workspace, "api", tmp_path / "api", {"api.py": SERVICE, **extra})
    revisions = [(repo.id, (await published_snapshot(db, workspace, repo)).revision) for repo in (web, api)]

    graph = await load_workspace_graph(
        db, workspace_id=workspace, repository_ids=[web.id, api.id], declarations=[declaration(*revisions)]
    )

    assert (len(graph.links), [row["code"] for row in graph.contract_warnings]) == (links, codes)
