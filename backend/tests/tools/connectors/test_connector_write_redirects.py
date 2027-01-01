"""A connector write is sent once: neither a redirect nor a login page in place of its answer is a delivery."""

from __future__ import annotations

import httpx
import pytest

from app.services.outbound_egress import CONNECTION_GITHUB
from app.services.workflow_runs.platform import dispatch
from app.services.workflow_runs.platform.write_evidence import never_sent
from app.tools import confluence, grafana
from app.tools.bitbucket_impl import _bitbucket_cloud
from app.tools.bitbucket_impl import _bitbucket_internal_network as bitbucket
from app.tools.connectors import common, github_pull_requests
from app.tools.context import ToolContext
from app.tools.jira_impl import _jira_helpers_api as jira

BASE = "https://tracker.example.test"
REDIRECTS = [301, 302, 303, 307, 308]
CONFIG = {"bitbucket_url": BASE, "bitbucket_auth_mode": "bearer_pat", "bitbucket_token": "t", "grafana_url": BASE,
          "confluence_url": BASE, "confluence_auth_mode": "bearer_pat", "confluence_token": "t",
          "confluence_allowed_spaces": ["DOC"]}


class Target:
    # Answers the first path with ``answer``; everything a redirect leads to looks like success.

    def __init__(self, answer: httpx.Response) -> None:
        self.answer, self.requests = answer, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == "/moved":
            return httpx.Response(200, json={"id": "9"})
        return self.answer

    def transport(self, *_args, **_kwargs) -> httpx.MockTransport:
        return httpx.MockTransport(self)

    @property
    def sent(self) -> list[str]:
        return [request.method for request in self.requests]


def _moved(status: int) -> httpx.Response:
    return httpx.Response(status, headers={"location": "/moved?ticket=s3cret"})


def _login_page() -> httpx.Response:
    return httpx.Response(200, html="<html>Log in</html>")


ANSWERS = [*(pytest.param(lambda status=status: _moved(status), id=str(status)) for status in REDIRECTS),
           pytest.param(_login_page, id="login-page")]


def _context(**extra) -> ToolContext:
    return ToolContext(user_id="u", project_ids=["p"], roles=[], session_id=None,
                       project_config={**CONFIG, **extra})


async def _unconfirmed(call, target: Target, method: str) -> None:
    with pytest.raises(httpx.HTTPStatusError) as unconfirmed:
        await call
    assert target.sent == [method]
    assert "write_unconfirmed" in str(unconfirmed.value) and "s3cret" not in str(unconfirmed.value)


@pytest.mark.parametrize("answer", ANSWERS)
@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
@pytest.mark.parametrize("helper", ["_http_json", "_http_form_json", "_http_response", "_http_text"])
async def test_the_shared_helpers_send_a_write_once(monkeypatch, helper, method, answer):
    target = Target(answer())
    monkeypatch.setattr(common, "egress_transport", target.transport)
    await _unconfirmed(getattr(common, helper)(method, f"{BASE}/a", connection=CONNECTION_GITHUB), target, method)


@pytest.mark.parametrize("answer", ANSWERS)
@pytest.mark.parametrize("method", ["POST", "PUT"])
async def test_a_bitbucket_server_write_is_sent_once(monkeypatch, method, answer):
    target = Target(answer())
    monkeypatch.setattr(bitbucket, "egress_transport", target.transport)
    send = getattr(bitbucket, f"_bitbucket_json_{method.lower()}")
    await _unconfirmed(send(_context(), "/rest/api/1.0/a", payload={}), target, method)


@pytest.mark.parametrize("answer", ANSWERS)
async def test_a_bitbucket_cloud_write_is_never_reported_as_done(monkeypatch, answer):
    target = Target(answer())
    monkeypatch.setattr(_bitbucket_cloud, "_transport", target.transport)
    context = _context(bitbucket_deployment="cloud", bitbucket_url="https://bitbucket.org", bitbucket_username="u")
    with pytest.raises(_bitbucket_cloud.CloudApiError) as unconfirmed:
        await _bitbucket_cloud.cloud_request(context, "POST", "/repositories/a/b/pullrequests/1/comments")
    assert target.sent == ["POST"]
    assert not never_sent(dispatch.read_outcome(_bitbucket_cloud.cloud_failure(unconfirmed.value)))


@pytest.mark.parametrize("answer", ANSWERS)
@pytest.mark.parametrize(("name", "method"), [
    ("_jira_api_post", "POST"), ("_jira_api_put", "PUT"), ("_jira_agile_post", "POST"), ("_jira_agile_put", "PUT")])
async def test_a_jira_write_is_sent_once(name, method, answer):
    target = Target(answer())
    async with httpx.AsyncClient(transport=target.transport(), follow_redirects=True) as client:
        call = getattr(jira, name)(client, BASE, "/issue/T-1", headers={}, payload={})
        await _unconfirmed(call, target, method)


@pytest.mark.parametrize("answer", ANSWERS)
async def test_a_confluence_page_is_created_once(monkeypatch, answer):
    target = Target(answer())
    monkeypatch.setattr("app.tools._confluence_access.egress_transport", target.transport)
    call = confluence.CreateConfluencePage().execute({"space_key": "DOC", "title": "t", "content": "c"}, _context())
    await _unconfirmed(call, target, "POST")


@pytest.mark.parametrize("answer", ANSWERS)
async def test_a_grafana_snapshot_is_created_once(monkeypatch, answer):
    target = Target(answer())
    monkeypatch.setattr(grafana, "egress_transport", target.transport)
    await _unconfirmed(grafana.CreateGrafanaSnapshot().execute({"dashboard": {}}, _context()), target, "POST")


@pytest.mark.parametrize(("method", "reads"), [("GET", False), ("HEAD", False), ("LIST", False), ("POST", True)])
async def test_a_read_still_follows_a_redirect(monkeypatch, method, reads):
    target = Target(_moved(307))
    monkeypatch.setattr(common, "egress_transport", target.transport)
    extra = {"reads": True} if reads else {}
    answer = await common._http_json(method, f"{BASE}/a", json_body={"q": 1}, connection=CONNECTION_GITHUB, **extra)
    assert answer == {"id": "9"} and target.sent == [method, method]
    assert target.requests[1].content == target.requests[0].content


async def test_bitbucket_reads_still_follow_a_redirect(monkeypatch):
    target = Target(_moved(302))
    monkeypatch.setattr(bitbucket, "egress_transport", target.transport)
    assert await bitbucket._bitbucket_json_get(_context(), "/rest/api/1.0/a") == {"id": "9"}


@pytest.mark.parametrize("answer", [httpx.Response(204, headers={"content-type": "text/html"}),
                                    httpx.Response(201, json={})])
async def test_an_answer_of_the_target_confirms_the_write(monkeypatch, answer):
    monkeypatch.setattr(common, "egress_transport", Target(answer).transport)
    assert await common._http_json("POST", f"{BASE}/a", connection=CONNECTION_GITHUB) == {}


async def test_an_unconfirmed_reviewer_request_does_not_fail_the_created_pull_request(monkeypatch):
    target = Target(_moved(307))
    monkeypatch.setattr(common, "egress_transport", target.transport)
    context = _context(github_token="t")
    assert await github_pull_requests._request_reviewers(context, "o", "r", 1, ["lead"]) == []
    assert target.sent == ["POST"]
