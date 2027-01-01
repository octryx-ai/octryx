"""Only exactly the issue asked for is used, and a rejected token, a rate limit or an outage ends the calls."""

import asyncio

import httpx
import pytest

from app.services.code_intelligence import github_issue_reader as module
from app.services.code_intelligence.github_issue_cache import IssueCache, Scope
from tests.services.code_intelligence.github_issue_support import (
    EVIDENCE,
    TARGET,
    install_github,
    issue_answer,
    issue_payload,
)

pytestmark = pytest.mark.asyncio

SCOPE = Scope("user", "workspace", "one")
OTHER = Scope("user", "workspace", "two")


@pytest.fixture
def github(monkeypatch):
    return install_github(monkeypatch)


def _read(number=7, scope=SCOPE):
    return module.IssueRead(("acme", "api", number), scope, "fake-token")


@pytest.mark.parametrize("fields", [
    {"pull_request": {}},
    {"number": 8},
    {"number": "7"},
    {"html_url": "https://github.com/acme/moved/issues/7"},
    {"html_url": "https://github.com/acme/api/pull/7"},
    {"html_url": None},
    {"url": "https://api.github.com/repos/acme/moved/issues/7"},
    {"title": None},
    {"title": " "},
])
async def test_an_answer_that_is_not_exactly_this_issue_is_dropped(github, fields):
    github.answer = lambda _request: httpx.Response(200, json=issue_payload(**fields))
    cache = IssueCache()
    assert await module.read_issues([_read()], cache) == ({}, True)
    assert cache.lookup(SCOPE, TARGET).evidence is None


async def test_an_issue_keeps_its_canonical_address_and_an_empty_body(github):
    github.answer = lambda _request: httpx.Response(200, json=issue_payload("Acme", "API", body=None))
    assert await module.read_issues([_read()], IssueCache()) == ({TARGET: {**EVIDENCE, "description": ""}}, True)


@pytest.mark.parametrize("response", [
    httpx.Response(301, headers={"Location": "https://api.github.com/repositories/1/issues/7"}),
    httpx.Response(403),
    httpx.Response(403, headers={"x-ratelimit-remaining": "41"}),
    httpx.Response(404),
    httpx.Response(200, content=b"not json"),
    httpx.Response(200, json=[]),
])
async def test_one_unreadable_issue_does_not_hide_the_next(github, response):
    github.answer = lambda request: response if request.url.path.endswith("/7") else issue_answer(request)
    found, complete = await module.read_issues([_read(7), _read(8)], IssueCache())
    assert list(found) == [("acme", "api", 8)] and complete
    assert len(github.requests) == 2  # The redirect was not followed.


async def test_an_oversized_answer_is_dropped(github, monkeypatch):
    monkeypatch.setattr(module, "MAX_RESPONSE_BYTES", 10)
    assert await module.read_issues([_read()], IssueCache()) == ({}, True)


@pytest.mark.parametrize(("status", "headers"), [
    (429, {}),
    (503, {}),
    (403, {"retry-after": "30"}),
    (403, {"x-ratelimit-remaining": "0"}),
    (None, {}),
])
async def test_a_limit_or_an_outage_stops_the_reads_and_keeps_what_was_found(github, caplog, status, headers):
    def answer(request):
        if request.url.path.endswith("/7"):
            return issue_answer(request)
        if status is None:
            raise httpx.ConnectError("private detail", request=request)
        return httpx.Response(status, headers=headers)

    github.answer = answer
    cache = IssueCache()
    found, complete = await module.read_issues([_read(number) for number in (7, 8, 9)], cache)
    assert list(found) == [TARGET] and not complete and len(github.requests) == 2
    assert cache.is_paused(SCOPE)
    assert cache.lookup(SCOPE, ("acme", "api", 8)) is None  # A failure is not an answer.
    assert "private detail" not in caplog.text and "fake-token" not in caplog.text


async def test_a_rejected_token_is_sent_once_and_another_connection_still_reads(github):
    github.answer = lambda request: issue_answer(request) if request.url.path.endswith("/9") else httpx.Response(401)
    cache = IssueCache()
    found, complete = await module.read_issues([_read(7), _read(8), _read(9, OTHER)], cache)
    assert list(found) == [("acme", "api", 9)] and not complete
    assert [request.url.path[-1] for request in github.requests] == ["7", "9"]
    assert cache.is_paused(SCOPE) and not cache.is_paused(OTHER)


@pytest.mark.parametrize(("asked", "seconds"), [
    (None, 60), ("5", 60), ("300", 300), ("86400", 900), ("Wed, 21 Oct 2026 07:28:00 GMT", 60), ("-1", 60),
])
async def test_the_pause_follows_github_within_bounds(asked, seconds):
    headers = {} if asked is None else {"retry-after": asked}
    assert module._pause_seconds(httpx.Response(429, headers=headers)) == seconds


async def test_the_whole_read_has_a_time_limit_and_keeps_earlier_answers(monkeypatch):
    async def slow(request):
        if not request.url.path.endswith("/7"):
            await asyncio.sleep(30)
        return issue_answer(request)

    monkeypatch.setattr(module, "egress_transport", lambda _connection: httpx.MockTransport(slow))
    monkeypatch.setattr(module, "TOTAL_SECONDS", 0.2)
    cache = IssueCache()
    assert await module.read_issues([_read(7), _read(8)], cache) == ({TARGET: EVIDENCE}, False)
    assert cache.lookup(SCOPE, TARGET).evidence == EVIDENCE


async def test_the_token_is_not_in_the_representation():
    assert "fake-token" not in repr(_read())
