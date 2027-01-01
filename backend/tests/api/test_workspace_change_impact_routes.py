"""The combined change impact reads only selected, readable repositories, and a read-only key may ask for it."""

from __future__ import annotations

import uuid

import pytest

from app.api.routes.workspaces import workspace_code_graph
from app.models import Project, WorkItem
from app.services.code_intelligence import work_evidence
from tests.api.test_workspace_code_graph_routes import (
    CLOSED,
    CONSUMER_REVISION,
    PROVIDER_REVISION,
    _declare,
    _evidence,
    _url,
)
from tests.knowledge_evidence_seed_support import seed_member, seed_outsider
from tests.policy_engine_support import bearer
from tests.services.auth.api_key_support import key_headers
from tests.services.code_intelligence.workspace_graph_support import add_graph, add_repository, add_workspace

pytestmark = pytest.mark.asyncio


def _file(name: str) -> dict:
    return {f"{name}.py": {"node_type": "file", "path": f"src/{name}.py"}}


async def _world(db):
    workspace = await add_workspace(db)
    member = await seed_member(db, workspace_id=workspace, role="member")
    provider, consumer = await add_repository(db, workspace, "provider"), await add_repository(db, workspace, "web")
    await add_graph(
        db, provider, {**_file("api"), "api": {"node_metadata": _evidence("provider", 4)}, "handler": {}},
        [("handler", "api", "calls")], revision=PROVIDER_REVISION)
    await add_graph(
        db, consumer, {**_file("client"), "client": {"node_metadata": _evidence("consumer", 3)}, "page": {},
                       "check": {"node_type": "test", "path": "tests/test_page.py"}},
        [("page", "client", "calls"), ("page", "check", "tested_by")], revision=CONSUMER_REVISION)
    await db.commit()
    return workspace, member, provider, consumer


def _changed(repo, revision: str, path: str) -> dict:
    return {"repository": repo.id, "revision": revision, "path": path}


def _body(provider, *others) -> dict:
    return {"repository_ids": [provider.id, *(repo.id for repo in others)],
            "files": [_changed(provider, PROVIDER_REVISION, "src/api.py")]}


async def test_a_change_crosses_a_declared_contract_only_into_a_selected_repository(client, db):
    workspace, member, provider, consumer = await _world(db)
    await _declare(db, workspace, provider, consumer, member)
    url, body = _url(workspace, "change-impact"), _body(provider, consumer)
    body["files"].append(_changed(consumer, CONSUMER_REVISION, "src/client.py"))

    response = await client.post(url, json=body, headers=bearer(member))

    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "private, no-store"
    result = response.json()
    assert (result["workspace_id"], result["status"], result["limits_reached"]) == (workspace, "ready", [])
    assert {(row["repository"], row["revision"], row["path"]) for row in result["affected_files"]} == {
        (provider.id, PROVIDER_REVISION, "src/handler.py"),
        (consumer.id, CONSUMER_REVISION, "src/client.py"),
        (consumer.id, CONSUMER_REVISION, "src/page.py")}
    assert result["test_candidates"] == [_changed(consumer, CONSUMER_REVISION, "tests/test_page.py")]
    assert len(result["analyzed_files"]) == 2
    assert {row["id"] for row in result["repositories"]} == {provider.id, consumer.id}

    alone = await client.post(url, json=_body(provider), headers=bearer(member))
    assert [row["path"] for row in alone.json()["affected_files"]] == ["src/handler.py"]
    assert consumer.id not in alone.text


async def test_an_unverified_contract_makes_the_result_partial(client, db):
    workspace, member, provider, consumer = await _world(db)
    await _declare(db, workspace, provider, consumer, member, {"provider_revision": "main"})
    response = await client.post(
        _url(workspace, "change-impact"), json=_body(provider, consumer), headers=bearer(member))
    assert response.json()["status"] == "partial"
    assert [row["path"] for row in response.json()["affected_files"]] == ["src/handler.py"]


async def test_one_refused_repository_refuses_the_request_without_a_hint(client, db):
    workspace, member, provider, _ = await _world(db)
    foreign = await add_repository(db, await add_workspace(db), "foreign")
    closed = await add_repository(db, workspace, "closed", config_json=CLOSED)
    inactive = await add_repository(db, workspace, "inactive", is_active=False)
    await db.commit()
    answers = []
    for refused in (str(uuid.uuid4()), foreign.id, closed.id, inactive.id):
        body = _body(provider)
        body["repository_ids"].append(refused)
        response = await client.post(_url(workspace, "change-impact"), json=body, headers=bearer(member))
        assert refused not in response.text
        answers.append((response.status_code, response.json()["detail"]))
    assert answers[0][0] == 404 and answers[0][1]["code"] == "repository_not_found"
    assert all(answer == answers[0] for answer in answers)


async def test_only_a_signed_in_member_of_the_active_workspace_reads(client, db):
    workspace, member, provider, _ = await _world(db)
    other = await add_workspace(db)
    outsider, elsewhere = await seed_outsider(db), await seed_member(db, workspace_id=other, role="owner")
    await db.commit()
    url, body = _url(workspace, "change-impact"), _body(provider)

    assert (await client.post(url, json=body)).status_code == 401
    for caller in (outsider, elsewhere):
        assert (await client.post(url, json=body, headers=bearer(caller))).status_code == 404
    forged = await client.post(_url(other, "change-impact"), json=body, headers=bearer(elsewhere))
    assert forged.status_code == 404 and provider.id not in forged.text

    (await db.get(Project, workspace)).is_active = False
    await db.commit()
    assert (await client.post(url, json=body, headers=bearer(member))).status_code == 404


async def test_a_key_needs_only_the_source_read_scope(client, db):
    workspace, member, provider, _ = await _world(db)

    async def status(scopes: list[str]) -> int:
        headers = await key_headers(db, member, scopes, project_id=workspace)
        return (await client.post(
            _url(workspace, "change-impact"), json=_body(provider), headers=headers)).status_code

    assert await status(["project:read", "workflow:read"]) == 403
    assert await status(["source_control:read"]) == 200


async def test_rationale_reaches_a_member_but_not_a_key_or_another_workspace(client, db, monkeypatch):
    workspace, member, provider, _ = await _world(db)
    other = await add_workspace(db)
    limit = work_evidence.MAX_DESCRIPTION_CHARS
    for key, project, text in (
        ("APP-21", workspace, "Stale cache.\n" + "x" * 2 * limit), ("APP-22", other, "Foreign text."),
    ):
        db.add(WorkItem(project_id=project, source_type="jira", source_instance=project, source_key=key,
                        title=f"Title {key}", description=text))
    await db.commit()
    seen, reason = [], [{"kind": "cause", "quote": "Stale cache.", "line": 1}]

    async def impact(*_args, **_kwargs):
        return {"insights": [{"kind": "history", "ticket": key} for key in ("APP-21", "APP-22")]}

    def extract(text, *, refuse):
        seen.append(text)
        return reason

    monkeypatch.setattr(workspace_code_graph, "get_workspace_change_impact", impact)
    monkeypatch.setattr(work_evidence, "extract_rationale", extract)

    async def insights(headers):
        response = await client.post(_url(workspace, "change-impact"), json=_body(provider), headers=headers)
        assert response.status_code == 200, response.text
        return response.json()["insights"]

    found, foreign = await insights(bearer(member))
    assert (found["work_item_title"], found["rationale"]) == ("Title APP-21", reason)
    assert foreign == {"kind": "history", "ticket": "APP-22"}
    assert seen == ["Stale cache."]

    key = await key_headers(db, member, ["source_control:read"], project_id=workspace)
    assert await insights(key) == [{"kind": "history", "ticket": "APP-21"}, foreign]
    assert len(seen) == 1


async def test_an_issue_number_resolves_only_within_the_repository_that_names_it(client, db, monkeypatch):
    workspace, member, provider, consumer = await _world(db)
    for repo, name in ((provider, "provider"), (consumer, "web")):
        repo.provider, repo.remote_url = "github", f"https://github.com/acme/{name}.git"
    item = WorkItem(project_id=workspace, source_type="github", source_instance="acme/provider",
                    source_project_key="acme/provider", source_key="7", title="Fix the provider",
                    source_url="https://github.com/acme/provider/issues/7")
    db.add(item)
    await db.commit()
    item_id = item.id
    rows = [{"kind": "history", "repository": repo.id, "ticket": "#7"} for repo in (provider, consumer)]

    async def impact(*_args, **_kwargs):
        return {"insights": [dict(row) for row in rows]}

    async def no_github(*_args):
        return {}

    monkeypatch.setattr(workspace_code_graph, "get_workspace_change_impact", impact)
    monkeypatch.setattr("app.connector_packs.github.issue_evidence.read", no_github)
    url, body = _url(workspace, "change-impact"), _body(provider, consumer)

    response = await client.post(url, json=body, headers=bearer(member))
    assert response.status_code == 200, response.text
    assert response.json()["insights"] == [
        {**rows[0], "work_item_id": item_id, "work_item_title": "Fix the provider"}, rows[1]]

    key = await key_headers(db, member, ["source_control:read"], project_id=workspace)
    assert (await client.post(url, json=body, headers=key)).json()["insights"] == rows


async def test_an_origin_outside_the_selection_is_refused(client, db):
    workspace, member, provider, consumer = await _world(db)
    body = _body(provider)
    body["files"].append(_changed(consumer, CONSUMER_REVISION, "src/client.py"))
    response = await client.post(_url(workspace, "change-impact"), json=body, headers=bearer(member))
    assert (response.status_code, response.json()["detail"]["code"]) == (422, "repository_not_selected")


@pytest.mark.parametrize("changes", [
    {"files": []},
    {"files": "many"},
    {"repository_ids": []},
    {"repository_ids": [f"r{index}" for index in range(26)]},
    {"depth": 3},
])
async def test_an_invalid_request_is_refused(client, db, changes):
    workspace, member, provider, _ = await _world(db)
    body = {**_body(provider), **changes}
    if changes.get("files") == "many":
        body["files"] = [_changed(provider, PROVIDER_REVISION, f"src/{index}.py") for index in range(301)]
    response = await client.post(_url(workspace, "change-impact"), json=body, headers=bearer(member))
    assert response.status_code == 422, response.text
