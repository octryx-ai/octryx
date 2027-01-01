"""knowledge_retrieve keeps accepting its older limits and states the one it applied."""

import pytest

from app.tool_definitions.knowledge import get_knowledge_definitions
from app.tools.knowledge_evidence.search import KnowledgeSearchTool
from app.tools.knowledge_impl._knowledge_retrieve import KnowledgeRetrieveTool
from tests.knowledge_evidence_seed_support import tool_context
from tests.services.knowledge.access.test_knowledge_workspace_bindings import QUERY, _world


@pytest.mark.parametrize(("requested", "applied"), [(None, 8), (3, 3), (20, 20), (21, 20), (25, 20)])
async def test_the_applied_limit_is_reported(db, monkeypatch, requested, applied):
    _, user, _, project, _, _ = await _world(db)
    context = tool_context(user_id=user.id, project_id=project, project_ids=[project], db=db)
    used = []
    search = KnowledgeSearchTool.search_in_scope

    async def recorded(self, params, *args, **kwargs):
        used.append(params["limit"])
        return await search(self, params, *args, **kwargs)

    monkeypatch.setattr(KnowledgeSearchTool, "search_in_scope", recorded)
    params = {"query": QUERY} if requested is None else {"query": QUERY, "limit": requested}
    result = await KnowledgeRetrieveTool().execute(params, context)
    assert result["evidence"] and used == [applied]
    assert result["result_limit"] == {"requested": requested or 8, "applied": applied, "maximum": 20,
                               "capped": (requested or 8) > applied}


@pytest.mark.parametrize("invalid", [0, 26, True, "5"])
async def test_invalid_limits_stay_rejected(db, invalid):
    _, user, _, project, _, _ = await _world(db)
    context = tool_context(user_id=user.id, project_id=project, project_ids=[project], db=db)
    result = await KnowledgeRetrieveTool().execute({"query": QUERY, "limit": invalid}, context)
    assert "error" in result and "evidence" not in result


def test_the_schema_states_the_real_maximum():
    schema = get_knowledge_definitions()["knowledge_retrieve"]["function"]["parameters"]["properties"]["limit"]
    assert "1-20" in schema["description"]
