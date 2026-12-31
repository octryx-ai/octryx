"""Inbound change sources read Jira and ServiceNow through their connection, without the Work adapters."""

from __future__ import annotations

import json
import sys
from datetime import timedelta
from types import SimpleNamespace

import httpx
import pytest

from app.connector_packs.jira import poll as jira_poll
from app.connector_packs.servicenow import poll as servicenow_poll
from app.services.secure_work.intake import connection_access, connections
from app.time_utils import utc_now

pytestmark = pytest.mark.asyncio

SERVER = {"jira_url": "https://jira.example.test", "jira_auth_mode": "bearer_pat", "jira_token": "t"}
CLOUD = {"jira_url": "https://x.atlassian.net", "jira_auth_mode": "cloud_api_token", "jira_email": "b@x.test",
         "jira_token": "t"}
SNOW = {"servicenow_url": "https://sn.example.test", "servicenow_auth_mode": "basic", "servicenow_username": "u",
        "servicenow_password": "p"}
HOOK = SimpleNamespace(project_id="p1", poll_query="project = OPS")


@pytest.fixture(autouse=True)
def _no_work_adapters(monkeypatch):
    for name in ("jira.jira_connector", "servicenow.source"):
        monkeypatch.setitem(sys.modules, f"app.services.secure_work.{name}", None)


def _serve(monkeypatch, config, answer):
    seen: list[httpx.Request] = []

    async def resolved(_db, project_id, _tool, _connection, **_kwargs):
        assert project_id == "p1"
        return config

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return answer(request)

    monkeypatch.setattr(connections, "connection_config_of", resolved)
    monkeypatch.setattr(connection_access, "egress_transport", lambda _name: httpx.MockTransport(handle))
    return seen


def _issue(number: int) -> dict:
    return {"key": f"OPS-{number}", "fields": {"summary": "S", "status": {"name": "Open"},
                                               "priority": {"name": "High"}, "updated": "2026-01-01T10:00:00.000+0100"}}


async def _jira(db, limit=50):
    return await jira_poll.fetch(db, HOOK, utc_now() - timedelta(minutes=5), limit,
                                                  open_access=jira_poll.jira_access)


async def test_a_data_center_reads_every_page_up_to_the_limit(db, monkeypatch):
    def answer(request):
        start = int(request.url.params["startAt"])
        return httpx.Response(200, json={"total": 3, "issues": [_issue(n) for n in range(start, min(start + 2, 3))]})

    seen = _serve(monkeypatch, SERVER, answer)
    changes = await _jira(db)
    assert [change["key"] for change in changes] == ["OPS-0", "OPS-1", "OPS-2"]
    assert changes[0] == {"key": "OPS-0", "summary": "S", "status": "Open", "priority": "High",
                          "updated": "2026-01-01T10:00:00.000+0100", "_updated_utc": "2026-01-01T09:00:00"}
    assert seen[0].url.params["jql"].startswith("(project = OPS) AND updated >= -")
    assert seen[0].headers["Authorization"] == "Bearer t"


async def test_cloud_searches_with_the_token_api(db, monkeypatch):
    seen = _serve(monkeypatch, CLOUD,
                  lambda _r: httpx.Response(200, json={"issues": [_issue(1)], "isLast": True}))
    assert len(await _jira(db)) == 1
    assert seen[0].url.path == "/rest/api/3/search/jql"
    assert "updated ASC" in json.loads(seen[0].content)["jql"]


@pytest.mark.parametrize("config", [SERVER, CLOUD])
@pytest.mark.parametrize("answer", [httpx.Response(200, json={"message": "sign in"}),
                                    httpx.Response(200, text="<html>login</html>")])
async def test_an_unusable_answer_is_a_failure_not_an_empty_listing(db, monkeypatch, config, answer):
    _serve(monkeypatch, config, lambda _r: httpx.Response(200, content=answer.content))
    with pytest.raises(Exception, match="tracker_answer_unusable"):
        await _jira(db)


@pytest.mark.parametrize("config", [None, {}, {"jira_url": "https://jira.example.test"}])
async def test_an_unconfigured_jira_is_named(db, monkeypatch, config):
    seen = _serve(monkeypatch, config, lambda _r: httpx.Response(500))
    with pytest.raises(RuntimeError, match="jira_connection_not_configured"):
        await _jira(db)
    assert seen == []


async def _snow(db):
    hook = SimpleNamespace(project_id="p1", poll_query="priority=1")
    return await servicenow_poll.fetch(db, hook, utc_now() - timedelta(minutes=5), 50,
                                                        open_access=servicenow_poll.servicenow_access)


async def test_servicenow_changes_are_read_through_the_connection(db, monkeypatch):
    record = {"number": "INC1", "short_description": "Down", "state": "1", "priority": "1",
              "sys_updated_on": "2026-01-01 10:00:00"}
    seen = _serve(monkeypatch, SNOW, lambda _r: httpx.Response(200, json={"result": [record]}))
    assert await _snow(db) == [{**record, "_updated_utc": "2026-01-01T10:00:00"}]
    assert seen[0].url.path == "/api/now/table/incident"
    assert seen[0].url.params["sysparm_query"].startswith("priority=1^sys_updated_onRELATIVEGT@minute@ago@")


@pytest.mark.parametrize(("config", "answer", "code"), [
    (None, httpx.Response(200), "servicenow_connection_not_configured"),
    ({"servicenow_url": "https://sn.example.test"}, httpx.Response(200), "servicenow_connection_not_configured"),
    (SNOW, httpx.Response(401), "servicenow_read_failed"),
    (SNOW, httpx.Response(200, text="<html>"), "tracker_answer_unusable"),
    (SNOW, httpx.ConnectError("down"), "servicenow_endpoint_unreachable"),
])
async def test_a_servicenow_failure_is_named(db, monkeypatch, config, answer, code):
    def handle(_request):
        if isinstance(answer, Exception):
            raise answer
        return answer

    _serve(monkeypatch, config, handle)
    with pytest.raises(RuntimeError, match=code):
        await _snow(db)
