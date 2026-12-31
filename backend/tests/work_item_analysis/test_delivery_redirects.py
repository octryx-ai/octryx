import httpx
import pytest

from app.services.jenkins_client import JenkinsClient, JenkinsClientError, JenkinsRuntimeConfig
from app.services.work_item_analysis import reporter_questions
from tests.work_item_analysis.test_reporter_questions import _ask, _setup

pytestmark = pytest.mark.asyncio


class Target:
    def __init__(self, status):
        self.status = status
        self.calls = []

    def respond(self, request):
        self.calls.append(request.method)
        if len(self.calls) == 1:
            return httpx.Response(self.status, headers={"location": "/login"}, text="<html>Login</html>")
        return httpx.Response(200, json={"id": "unexpected"})


@pytest.mark.parametrize("status", [303, 307, 308, 200])
async def test_a_reporter_comment_needs_a_receipt_and_never_follows_redirects(db, monkeypatch, status):
    env, row, _ = await _setup(db, monkeypatch)
    target = Target(status)
    monkeypatch.setattr(reporter_questions, "egress_transport", lambda *_a, **_kw: httpx.MockTransport(target.respond))
    result = await _ask(db, env, row)
    assert target.calls == ["POST"]
    assert result["state"] == reporter_questions.STATE_FAILED


@pytest.mark.parametrize("status", [303, 307, 308])
async def test_a_build_redirect_cannot_trigger_a_second_request(status):
    target = Target(status)

    def factory(**kwargs):
        return httpx.AsyncClient(transport=httpx.MockTransport(target.respond), **kwargs)

    client = JenkinsClient(JenkinsRuntimeConfig(base_url="https://ci.example.test"), client_factory=factory)
    with pytest.raises(JenkinsClientError):
        await client.trigger_build("example")
    assert target.calls == ["POST"]
