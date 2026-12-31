"""Keep static mount proof on the indexed handler only for the revision it describes."""

import pytest

from app.services.code_intelligence.indexing import run_code_index
from tests.services.code_intelligence.contract_inputs_support import evidence, index_repository, published_snapshot
from tests.services.code_intelligence.workspace_graph_support import add_workspace


@pytest.mark.asyncio
async def test_index_publishes_and_replaces_cross_file_route_proof(db, tmp_path):
    workspace = await add_workspace(db)
    server = """from fastapi import FastAPI
from handlers import router
app = FastAPI()
app.include_router(router, prefix="/v1")
"""
    handler = """from fastapi import APIRouter
router = APIRouter(prefix="/v1")
@router.get("/items")
def read(): pass
"""
    root = tmp_path / "api"
    repo = await index_repository(db, workspace, "api", root, {"api.py": server, "handlers.py": handler})
    before = await published_snapshot(db, workspace, repo)
    assert evidence(before) == {
        "read": [{"side": "provider", "method": "GET", "route": "/v1/v1/items", "line": 3, "complete": True}]
    }
    (root / "api.py").write_text(server.replace('"/v1"', "setting"), encoding="utf-8")
    await run_code_index(db, repository_id=repo.id, force=True, trigger="test")
    after = await published_snapshot(db, workspace, repo)
    assert evidence(after) == {}
