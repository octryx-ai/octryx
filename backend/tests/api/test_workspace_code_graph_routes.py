"""The Workspace code graph routes read only selected, active and readable repositories of the caller's Workspace."""

from __future__ import annotations

import uuid

import pytest

from app.models import Project, UserProject, WorkRepositoryProfile
from app.services.code_intelligence import contract_inputs
from tests.knowledge_evidence_seed_support import seed_member, seed_outsider
from tests.policy_engine_support import bearer
from tests.services.auth.api_key_support import key_headers
from tests.services.code_intelligence.workspace_graph_support import add_graph, add_repository, add_workspace

pytestmark = pytest.mark.asyncio

PROVIDER_REVISION, CONSUMER_REVISION = "a" * 40, "b" * 40
CLOSED = {"operation_policy": {"read": False}}


def _url(workspace: str, name: str) -> str:
    return f"/api/v1/workspaces/{workspace}/repositories/code-graph/{name}"


def _evidence(side: str, line: int) -> dict:
    return {"http_contracts": [{"side": side, "method": "GET", "route": "/items", "line": line, "complete": True}]}


async def _world(db):
    workspace = await add_workspace(db)
    member = await seed_member(db, workspace_id=workspace, role="member")
    provider, consumer = await add_repository(db, workspace, "provider"), await add_repository(db, workspace, "web")
    _, _, service = await add_graph(
        db, provider, {"api": {"node_metadata": _evidence("provider", 4)}, "handler": {}},
        [("handler", "api", "calls")], revision=PROVIDER_REVISION)
    await add_graph(db, consumer, {"client": {"node_metadata": _evidence("consumer", 3)}}, revision=CONSUMER_REVISION)
    await db.commit()
    return workspace, member, provider, consumer, service


async def _declare(db, workspace: str, provider, consumer, member: str, *changes: dict) -> None:
    row = {
        "method": "GET", "route": "/items",
        "consumer": consumer.id, "consumer_revision": CONSUMER_REVISION, "consumer_path": "src/client.py",
        "consumer_line": 3, "consumer_operation": "client",
        "provider": provider.id, "provider_revision": PROVIDER_REVISION, "provider_path": "src/api.py",
        "provider_line": 4, "provider_operation": "api"}
    db.add(WorkRepositoryProfile(
        created_by=member, project_id=workspace, code_repository_id=consumer.id, name="web", is_active=True,
        multi_repo_dependencies_json=[{**row, **change} for change in changes or ({},)]))
    await db.commit()


async def test_a_member_lists_only_active_and_readable_repositories(client, db):
    workspace, member, provider, consumer, _ = await _world(db)
    await add_repository(db, workspace, "closed", config_json=CLOSED)
    await add_repository(db, workspace, "inactive", is_active=False)
    await add_repository(db, await add_workspace(db), "foreign")
    await db.commit()

    response = await client.get(_url(workspace, "repositories"), headers=bearer(member))

    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "private, no-store"
    body = response.json()
    assert (body["workspace_id"], body["max_selection"]) == (workspace, 25)
    assert [item["id"] for item in body["items"]] == [provider.id, consumer.id]
    assert set(body["items"][0]) == {"id", "name", "provider", "default_branch", "index_status", "last_indexed_at"}


async def test_the_summary_counts_the_selection_and_verifies_stored_declarations(client, db):
    workspace, member, provider, consumer, _ = await _world(db)
    url, both = _url(workspace, "summary"), {"repository_ids": [provider.id, consumer.id]}
    undeclared = (await client.get(url, params=both, headers=bearer(member))).json()
    assert undeclared["contracts"] == {"status": "not_declared", "link_count": 0, "warnings": [], "limits_reached": []}
    assert undeclared["totals"] == {"repositories_counted": 2, "nodes": 3, "edges": 1}

    await _declare(db, workspace, provider, consumer, member)
    declared = (await client.get(url, params=both, headers=bearer(member))).json()
    assert declared["contracts"] == {"status": "verified", "link_count": 1, "warnings": [], "limits_reached": []}

    alone = (await client.get(url, params={"repository_ids": provider.id}, headers=bearer(member))).json()
    assert alone["contracts"]["status"] == "not_declared" and [row["id"] for row in alone["repositories"]] == [
        provider.id]
    assert consumer.id not in str(alone)


async def test_impact_crosses_a_declared_contract_only_into_a_selected_repository(client, db):
    workspace, member, provider, consumer, service = await _world(db)
    await _declare(db, workspace, provider, consumer, member)
    url, start = _url(workspace, "impact"), {"repository_id": provider.id, "node_id": service["api"]}

    both = await client.get(url, params={**start, "repository_ids": [provider.id, consumer.id]}, headers=bearer(member))
    assert both.status_code == 200, both.text
    assert (both.json()["status"], both.json()["contract_link_count"]) == ("ready", 1)
    assert {(row["repository"], row["path"]) for row in both.json()["affected_files"]} == {
        (provider.id, "src/handler.py"), (consumer.id, "src/client.py")}

    alone = await client.get(url, params={**start, "repository_ids": provider.id}, headers=bearer(member))
    assert alone.json()["contract_link_count"] == 0 and consumer.id not in alone.text

    stale = await client.get(url, params={**start, "repository_ids": provider.id, "expected_revision": "old"},
                             headers=bearer(member))
    assert (stale.status_code, stale.json()["status"], stale.json()["paths"]) == (200, "revision_mismatch", [])


async def test_the_architecture_links_files_across_selected_repositories_only(client, db):
    workspace, member, provider, consumer, _ = await _world(db)
    await _declare(db, workspace, provider, consumer, member)
    url, both = _url(workspace, "architecture"), {"repository_ids": [provider.id, consumer.id]}

    response = await client.get(url, params=both, headers=bearer(member))
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "private, no-store"
    body = response.json()
    assert (body["workspace_id"], body["status"], body["limits_reached"]) == (workspace, "ready", [])
    files = {row["id"]: (row["repository"], row["revision"], row["path"]) for row in body["files"]}
    api = (provider.id, PROVIDER_REVISION, "src/api.py")
    links = {(files[row["source"]], files[row["target"]]): (row["count"], row["verified"], row["relations"])
             for row in body["links"]}
    assert links == {
        ((provider.id, PROVIDER_REVISION, "src/handler.py"), api): (1, True, ["calls"]),
        ((consumer.id, CONSUMER_REVISION, "src/client.py"), api): (1, False, ["consumes"])}

    # The declaration now names a repository outside the selection, so it is left out and the map says so.
    alone = await client.get(url, params={"repository_ids": consumer.id}, headers=bearer(member))
    assert (alone.json()["status"], alone.json()["links"]) == ("partial", [])
    assert provider.id not in alone.text


@pytest.mark.parametrize("repository_ids", [None, "", "a\x00b", [f"r{index}" for index in range(26)]])
async def test_an_invalid_architecture_selection_is_refused(client, db, repository_ids):
    workspace, member, *_ = await _world(db)
    params = {} if repository_ids is None else {"repository_ids": repository_ids}
    response = await client.get(_url(workspace, "architecture"), params=params, headers=bearer(member))
    assert response.status_code == 422, response.text


@pytest.mark.parametrize(("changes", "links", "code"), [
    ([{"provider_revision": "main"}], 0, "invalid_declaration"),
    ([{}, {"provider_revision": "main"}], 1, "invalid_declaration"),
    ([{}, {"consumer_line": "3"}], 1, "invalid_declaration"),
    ([{}, {"consumer_line": 9}], 1, "declaration_limit"),
])
async def test_a_declaration_that_is_not_used_is_reported(client, db, monkeypatch, changes, links, code):
    workspace, member, provider, consumer, service = await _world(db)
    await _declare(db, workspace, provider, consumer, member, *changes)
    monkeypatch.setattr(contract_inputs, "MAX_LOADED_DECLARATIONS", 1)
    params = {"repository_ids": [provider.id, consumer.id]}
    summary = await client.get(_url(workspace, "summary"), params=params, headers=bearer(member))
    contracts = summary.json()["contracts"]
    assert (contracts["status"], contracts["link_count"]) == ("partial", links)
    assert [row["code"] for row in contracts["warnings"]] == [code]

    impact = (await client.get(_url(workspace, "impact"), headers=bearer(member), params={
        **params, "repository_id": provider.id, "node_id": service["api"]})).json()
    assert (impact["status"], impact["contract_link_count"]) == ("partial", links)
    assert impact["contract_warnings"] == contracts["warnings"]


async def test_a_declaration_outside_the_selection_is_reported_without_its_repository(client, db):
    workspace, member, provider, consumer, _ = await _world(db)
    closed = await add_repository(db, workspace, "closed", config_json=CLOSED)
    foreign = await add_repository(db, await add_workspace(db), "foreign")
    unknown = str(uuid.uuid4())
    hidden = [closed.id, foreign.id, unknown]
    await _declare(db, workspace, provider, consumer, member, {}, *({"provider": key} for key in hidden))
    response = await client.get(_url(workspace, "summary"), headers=bearer(member),
                                params={"repository_ids": [provider.id, consumer.id]})
    contracts = response.json()["contracts"]
    assert (contracts["status"], contracts["link_count"]) == ("partial", 1)
    assert [set(row) for row in contracts["warnings"]] == [{"code", "message"}]
    assert contracts["warnings"][0]["code"] == "snapshot_missing"
    assert not any(key in response.text for key in hidden)


async def test_evidence_in_a_request_is_never_used(client, db):
    workspace, member, provider, consumer, service = await _world(db)
    response = await client.get(_url(workspace, "impact"), headers=bearer(member), params={
        "repository_ids": [provider.id, consumer.id], "repository_id": provider.id, "node_id": service["api"],
        "declarations": f'[{{"consumer": "{consumer.id}", "provider": "{provider.id}"}}]'})
    assert (response.status_code, response.json()["contract_link_count"]) == (200, 0)
    assert response.json()["contract_warnings"] == []


@pytest.mark.parametrize("name", ["summary", "architecture", "impact"])
async def test_one_refused_repository_refuses_the_request_without_a_hint(client, db, name):
    workspace, member, provider, _, _ = await _world(db)
    foreign = await add_repository(db, await add_workspace(db), "foreign")
    closed = await add_repository(db, workspace, "closed", config_json=CLOSED)
    inactive = await add_repository(db, workspace, "inactive", is_active=False)
    await db.commit()
    answers = []
    for refused in (str(uuid.uuid4()), foreign.id, closed.id, inactive.id):
        response = await client.get(_url(workspace, name), headers=bearer(member), params={
            "repository_ids": [provider.id, refused], "repository_id": refused, "query": "api"})
        assert refused not in response.text
        answers.append((response.status_code, response.json()["detail"]))
    assert answers[0][0] == 404 and answers[0][1]["code"] == "repository_not_found"
    assert all(answer == answers[0] for answer in answers)


@pytest.mark.parametrize("name", ["repositories", "summary", "architecture", "impact"])
async def test_only_a_signed_in_member_of_the_named_active_workspace_reads(client, db, name):
    workspace, member, provider, _, _ = await _world(db)
    other = await add_workspace(db)
    outsider, elsewhere = await seed_outsider(db), await seed_member(db, workspace_id=other, role="owner")
    await db.commit()
    params = {"repository_ids": provider.id, "repository_id": provider.id, "query": "api"}

    assert (await client.get(_url(workspace, name), params=params)).status_code == 401
    unknown = await client.get(_url(str(uuid.uuid4()), name), params=params, headers=bearer(outsider))
    for caller in (outsider, elsewhere):
        refused = await client.get(_url(workspace, name), params=params, headers=bearer(caller))
        assert (refused.status_code, refused.json()["detail"]) == (404, unknown.json()["detail"])
    # A Workspace of one's own never opens a repository of another one.
    forged = await client.get(_url(other, name), params=params, headers=bearer(elsewhere))
    assert provider.id not in forged.text and forged.status_code == (200 if name == "repositories" else 404)

    (await db.get(Project, workspace)).is_active = False
    await db.commit()
    assert (await client.get(_url(workspace, name), params=params, headers=bearer(member))).status_code == 404


@pytest.mark.parametrize("name", ["repositories", "summary", "architecture", "impact"])
async def test_a_key_needs_the_source_scope_and_stays_in_its_workspace(client, db, name):
    workspace, member, provider, _, _ = await _world(db)
    other = await add_workspace(db)
    db.add(UserProject(user_id=member, project_id=other, role="member"))
    await db.commit()
    params = {"repository_ids": provider.id, "repository_id": provider.id, "query": "api"}

    async def status(scopes: list[str], bound: str | None) -> int:
        headers = await key_headers(db, member, scopes, project_id=bound)
        return (await client.get(_url(workspace, name), params=params, headers=headers)).status_code

    assert await status(["project:read", "workflow:read"], workspace) == 403
    assert await status(["source_control:read"], other) == 404
    assert await status(["source_control:read"], workspace) == 200


@pytest.mark.parametrize(("changes", "code"), [
    ({"query": None}, "selector_required"),
    ({"repository_id": "another"}, "repository_not_selected"),
    ({"repository_ids": None}, None),
    ({"repository_ids": [f"r{index}" for index in range(26)]}, None),
    ({"depth": 7}, None),
    ({"max_nodes": 501}, None),
    ({"query": "a\x00b"}, None),
])
async def test_an_invalid_impact_request_is_refused(client, db, changes, code):
    workspace, member, provider, _, _ = await _world(db)
    params = {"repository_ids": [provider.id], "repository_id": provider.id, "query": "api", **changes}
    response = await client.get(_url(workspace, "impact"), headers=bearer(member),
                                params={key: value for key, value in params.items() if value is not None})
    assert response.status_code == 422, response.text
    if code:
        assert response.json()["detail"]["code"] == code
