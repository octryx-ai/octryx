"""The Explorer schema must follow the caller's source visibility on every read."""

from app.models.project.knowledge_source_acl import KnowledgeSourceAcl
from app.services.auth import create_access_token
from tests.services.knowledge.structured.test_structured_graph_surfacing import _full


async def test_live_graph_schema(client, db):
    user, auth = await _full(db)
    path = f"/api/v1/workspaces/{auth.project_id}/knowledge/graph/schema"
    headers = {"Authorization": f"Bearer {create_access_token(user.id)}"}
    assert (await client.get(path)).status_code == 401
    response = await client.get(path, headers=headers)
    assert response.status_code == 200
    first = response.json()
    assert first["workspace_id"] == auth.project_id
    assert sum(group["count"] for group in first["sources"]) == first["source_count"]
    assert any(item["type"] == "Incident" for item in first["classes"])
    assert any(row["relation"] == "caused_by" and row["source"] == "Incident" for row in first["relations"])
    db.add(KnowledgeSourceAcl(project_id=auth.project_id, source_key="servicenow.sn.inc", restriction="restricted"))
    await db.commit()
    second = (await client.get(path, headers=headers)).json()
    assert second["source_count"] == first["source_count"] - 1
    assert not any(row["relation"] == "caused_by" for row in second["relations"])
    assert "INC0000105 Null" not in str(second)


async def test_source_map_visibility(client, db):
    user, auth = await _full(db)
    path = f"/api/v1/workspaces/{auth.project_id}/knowledge/graph/source-map?query=INC0000105"
    headers = {"Authorization": f"Bearer {create_access_token(user.id)}"}
    assert (await client.get(path)).status_code == 401
    first = (await client.get(path, headers=headers)).json()
    assert first["items"][0]["match"] == "INC0000105"
    assert first["items"][0]["source_id"]
    assert (await client.get(path + "&title=missingxyz", headers=headers)).json()["total"] == 0
    db.add(KnowledgeSourceAcl(project_id=auth.project_id, source_key="servicenow.sn.inc", restriction="restricted"))
    await db.commit()
    second = (await client.get(path, headers=headers)).json()
    assert sum(second["groups"].values()) == sum(first["groups"].values()) - 1


async def test_schema_term_scope(client, db):
    user, auth = await _full(db)
    path = f"/api/v1/workspaces/{auth.project_id}/knowledge/graph/"
    headers = {"Authorization": f"Bearer {create_access_token(user.id)}"}
    term = "inc0000105"
    scope = (await client.get(path + "schema?query=" + term, headers=headers)).json()
    sources = (await client.get(path + "source-map?query=" + term, headers=headers)).json()
    assert scope["source_count"] == sum(sources["groups"].values())
    assert scope["match_count"] > 0 and scope["relations"]
    assert any(row["relation"] == "caused_by" for row in scope["relations"])
    for row in scope["relations"]:
        example = row["example"]
        assert term in example["from"].lower() or term in example["to"].lower()
    missing = (await client.get(path + "schema?query=absentxyz", headers=headers)).json()
    assert missing["node_count"] == missing["source_count"] == 0
    assert not missing["classes"] and not missing["relations"]
    db.add(KnowledgeSourceAcl(project_id=auth.project_id, source_key="servicenow.sn.inc", restriction="restricted"))
    await db.commit()
    hidden = (await client.get(path + "schema?query=" + term, headers=headers)).json()
    assert hidden["source_count"] == scope["source_count"] - 1
    assert not any(row["relation"] == "caused_by" for row in hidden["relations"])
