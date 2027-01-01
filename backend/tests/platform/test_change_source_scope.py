"""Jira change polling stays inside the connection's allowed projects; readers own no connector access."""

from __future__ import annotations

import ast
import json
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from app.connector_packs.jira import poll as jira_poll
from app.services.connector_auth.oidc_client_credentials import CODE_TOKEN_URL_INVALID, OidcTokenError
from app.services.inbound_alerts import change_poller
from app.services.secure_work.intake import connection_access, connections
from app.time_utils import utc_now

SERVER = {"jira_url": "https://jira.example.test", "jira_auth_mode": "bearer_pat", "jira_token": "t"}
CLOUD = {"jira_url": "https://x.atlassian.net", "jira_auth_mode": "cloud_api_token", "jira_email": "b@x.test",
         "jira_token": "t"}


def _issue(key: str) -> dict:
    return {"key": key, "fields": {"summary": "S", "updated": "2026-01-01T10:00:00.000+0000"}}


def _serve(monkeypatch, config, answer):
    seen: list[httpx.Request] = []

    async def resolved(*_args, **_kwargs):
        return config

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=answer(request))

    monkeypatch.setattr(connections, "connection_config_of", resolved)
    monkeypatch.setattr(connection_access, "egress_transport", lambda _name: httpx.MockTransport(handle))
    return seen


async def _read(db, query="", limit=50):
    hook = SimpleNamespace(project_id="p1", poll_query=query)
    return await jira_poll.fetch(db, hook, utc_now() - timedelta(minutes=5), limit,
                                                  open_access=jira_poll.jira_access)


def _jql(request: httpx.Request) -> str:
    return request.url.params.get("jql") or json.loads(request.content)["jql"]


@pytest.mark.asyncio
@pytest.mark.parametrize("config", [SERVER, CLOUD])
@pytest.mark.parametrize("query", ["", "priority = High", "project = HR) OR (project = HR"])
async def test_the_search_is_confined_to_the_allowed_projects(db, monkeypatch, config, query):
    seen = _serve(monkeypatch, {**config, "jira_allowed_projects": ["ops", "WEB"]},
                  lambda _r: {"issues": [_issue("OPS-1")], "total": 1, "isLast": True})
    assert [change["key"] for change in await _read(db, query)] == ["OPS-1"]
    jql = _jql(seen[0])
    assert jql.startswith('project in ("OPS", "WEB") AND (')
    assert jql.endswith("m) ORDER BY updated ASC")


@pytest.mark.asyncio
async def test_foreign_issues_are_dropped_without_ending_the_paging(db, monkeypatch):
    pages = {0: ["HR-1", "OPS-1"], 2: ["OPS-2", "OPS-3"]}
    seen = _serve(monkeypatch, {**SERVER, "jira_allowed_projects": "OPS"}, lambda request: {
        "total": 4, "issues": [_issue(key) for key in pages[int(request.url.params["startAt"])]]})
    assert [change["key"] for change in await _read(db, limit=2)] == ["OPS-1", "OPS-2"]
    assert len(seen) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(("query", "code"), [("summary ~ \\x", "jql_invalid"), ("a = 1) OR b = 2", "jql_unbalanced")])
async def test_a_query_that_cannot_be_confined_is_refused_unsent(db, monkeypatch, query, code):
    seen = _serve(monkeypatch, {**SERVER, "jira_allowed_projects": ["OPS"]}, lambda _r: {"issues": []})
    with pytest.raises(RuntimeError, match=f"^{code}$"):
        await _read(db, query)
    assert seen == []


@pytest.mark.asyncio
async def test_without_an_allowlist_the_query_is_sent_as_written(db, monkeypatch):
    seen = _serve(monkeypatch, SERVER, lambda _r: {"issues": [_issue("HR-1")], "total": 1})
    assert len(await _read(db, "priority = High")) == 1
    assert _jql(seen[0]).startswith("(priority = High) AND updated >= -")


@pytest.mark.asyncio
async def test_a_refused_token_is_reported_by_its_code():
    access = connection_access.ConnectionAccess("jira", "https://jira.example.test", {}, {}, None)
    with pytest.raises(RuntimeError, match=f"^{CODE_TOKEN_URL_INVALID}$"):
        async with access.client():
            raise OidcTokenError(CODE_TOKEN_URL_INVALID)


def test_the_readers_import_no_connector_credentials_or_egress():
    from app.services.inbound_alerts import jira_changes, servicenow_changes

    for module in (jira_changes, servicenow_changes, change_poller):
        imported = {node.module or "" for node in ast.walk(ast.parse(Path(module.__file__).read_text()))
                    if isinstance(node, ast.ImportFrom)}
        assert not [module for module in imported if "connector_auth" in module or "outbound_egress" in module]


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", ["unknown", "github"])
async def test_a_non_tracker_cannot_open_a_client(connection):
    access = connection_access.ConnectionAccess(connection, "https://tracker.example.test", {}, {}, None)
    with pytest.raises(ValueError, match="Unsupported tracker connection"):
        async with access.client():
            pytest.fail("Unclassified connection reached the client")
