from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services.code_intelligence.evidence_origins import repository_origins


@pytest.mark.asyncio
async def test_snapshot_uses_bound_origin_only_when_consistent():
    def repo(name, connector, cached=None):
        return SimpleNamespace(id=name, remote_url=cached, provider="knowledge_snapshot",
                               config_json={"central_source": {"connector_id": connector}})

    db = AsyncMock()
    db.execute.return_value = [("a", "connection", "https://github.com/example/one.git"), ("b", None, "invalid")]
    repos = [repo("registered", "a"), repo("moved", "a", "https://github.com/example/two"),
             repo("bad", "b"), repo("unbound", "c", "https://github.com/example/one")]
    connections = {}
    result = await repository_origins(db, "workspace", repos, connections=connections)
    assert connections == {"registered": "connection"}
    assert result == {"registered": ("https://github.com/example/one", "knowledge_snapshot")}
