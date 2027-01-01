"""The vector plan override stays inside its own search transaction."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.knowledge.evidence_index.postgres_client import PostgresEvidenceIndexClient


@pytest.mark.parametrize("params", [{"vector": "[1,0]"}, {"term": "guide"}, {"embedding": "[1,0]"}])
async def test_vector_plan_is_local_to_search(params):
    factory = MagicMock()
    session = factory.return_value.__aenter__.return_value
    session.begin = MagicMock()
    session.execute = AsyncMock(return_value=MagicMock())
    await PostgresEvidenceIndexClient(factory)._execute("SELECT 1", params, rows=True)
    statements = [str(call.args[0]) for call in session.execute.await_args_list]
    assert ("SET LOCAL plan_cache_mode = force_custom_plan" in statements) == ("vector" in params)
    assert statements[-1] == "SELECT 1"
