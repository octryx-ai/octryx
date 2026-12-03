from __future__ import annotations

import httpx
import pytest

from app.services.model_gateway import upstream_retry
from app.services.model_gateway.health import state
from app.services.model_gateway.inbound.refusals import InboundRefusal
from app.services.model_gateway.inbound.upstream import (
    MESSAGES_PATH,
    REASON_MODEL_GATEWAY_DOWN,
    UpstreamAnswer,
    send_upstream,
)

BASE = "http://litellm.test:4000"


@pytest.fixture(autouse=True)
def waits(monkeypatch):
    state.forget_all()
    slept: list[float] = []

    async def sleep(seconds: float) -> None:
        slept.append(seconds)

    monkeypatch.setattr(upstream_retry, "sleep", sleep)
    yield slept
    state.forget_all()


class Upstream:
    def __init__(self, *answers) -> None:
        self.answers = list(answers)
        self.calls = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, type) and issubclass(answer, Exception):
            raise answer("upstream", request=request)
        return answer


async def _send(upstream: Upstream) -> tuple[httpx.Response | InboundRefusal, list[int]]:
    statuses: list[int] = []

    async def received(status: int) -> None:
        statuses.append(status)

    async with httpx.AsyncClient(base_url=BASE, transport=httpx.MockTransport(upstream)) as client:
        answer = await send_upstream(client, path=MESSAGES_PATH, body=b"{}", headers={}, received=received)
        if isinstance(answer, httpx.Response):
            await answer.aclose()
    return answer, statuses


@pytest.mark.asyncio
async def test_a_connection_that_never_opened_is_tried_again_and_served(waits):
    upstream = Upstream(httpx.ConnectError, httpx.Response(200, json={}))
    answer, statuses = await _send(upstream)
    assert isinstance(answer, httpx.Response) and answer.status_code == 200
    assert (upstream.calls, statuses, len(waits)) == (2, [200], 1)
    assert state.state_of(BASE) == state.STATE_UP


@pytest.mark.asyncio
async def test_a_rate_limit_with_a_short_retry_after_waits_for_it(waits):
    upstream = Upstream(httpx.Response(429, headers={"retry-after": "1"}), httpx.Response(200, json={}))
    answer, statuses = await _send(upstream)
    assert isinstance(answer, httpx.Response) and answer.status_code == 200
    assert (upstream.calls, waits, statuses) == (2, [1.0], [200])


@pytest.mark.asyncio
async def test_a_retry_after_beyond_the_budget_is_relayed_at_once(waits):
    upstream = Upstream(httpx.Response(429, headers={"retry-after": "60"}, json={}))
    answer, statuses = await _send(upstream)
    assert isinstance(answer, UpstreamAnswer) and answer.http_status == 429
    assert answer.headers["retry-after"] == "60"
    assert (upstream.calls, waits, statuses) == (1, [], [429])
    assert state.state_of(BASE) == state.STATE_DEGRADED


@pytest.mark.parametrize("status", [500, 504])
@pytest.mark.asyncio
async def test_an_answer_litellm_may_have_served_is_never_sent_twice(waits, status):
    upstream = Upstream(httpx.Response(status, json={}))
    answer, _statuses = await _send(upstream)
    assert isinstance(answer, UpstreamAnswer) and answer.http_status == status
    assert (upstream.calls, waits) == (1, [])


@pytest.mark.asyncio
async def test_a_read_timeout_after_the_request_was_sent_is_not_retried(waits):
    upstream = Upstream(httpx.ReadTimeout)
    answer, _statuses = await _send(upstream)
    assert isinstance(answer, InboundRefusal) and answer.http_status == 504
    assert (upstream.calls, waits) == (1, [])


@pytest.mark.asyncio
async def test_retries_stop_at_the_budget_and_an_outage_tells_the_engine_when_to_come_back(waits):
    upstream = Upstream(httpx.ConnectError)
    answer, statuses = await _send(upstream)
    assert upstream.calls == 1 + upstream_retry.INBOUND_RETRIES
    assert isinstance(answer, InboundRefusal) and statuses == []
    # The third connection in a row that never opened marks LiteLLM down.
    assert (answer.http_status, answer.reason) == (503, REASON_MODEL_GATEWAY_DOWN)
    assert answer.headers == {"retry-after": str(upstream_retry.DOWN_RETRY_AFTER_SECONDS), "x-should-retry": "true"}


@pytest.mark.asyncio
async def test_while_litellm_is_down_a_call_is_tried_once_without_waiting(waits):
    state.record_probe(BASE, ok=False, state="gateway_unreachable")
    upstream = Upstream(httpx.ConnectError)
    answer, _statuses = await _send(upstream)
    assert (upstream.calls, waits) == (1, [])
    assert isinstance(answer, InboundRefusal) and answer.reason == REASON_MODEL_GATEWAY_DOWN


@pytest.mark.asyncio
async def test_while_litellm_is_down_an_answer_still_gets_through_and_ends_the_outage(waits):
    state.record_probe(BASE, ok=False, state="gateway_unreachable")
    answer, _statuses = await _send(Upstream(httpx.Response(200, json={})))
    assert isinstance(answer, httpx.Response)
    assert state.state_of(BASE) == state.STATE_UP


@pytest.mark.parametrize(("value", "expected"), [("3", 3.0), ("", None), ("soon", None), (None, None)])
def test_retry_after_is_read_as_seconds(value, expected):
    assert upstream_retry.parse_retry_after(value) == expected


def test_retry_after_as_a_date_is_the_time_until_then():
    from datetime import timedelta
    from email.utils import format_datetime

    moment = upstream_retry.utc_now_aware() + timedelta(seconds=30)
    assert 25 < upstream_retry.parse_retry_after(format_datetime(moment, usegmt=True)) <= 30


@pytest.mark.asyncio
async def test_an_outage_past_the_window_tells_the_engine_to_stop_so_the_turn_ends(waits, monkeypatch):
    from datetime import timedelta

    state.record_probe(BASE, ok=False, state="gateway_unreachable")
    later = state.utc_now() + timedelta(seconds=upstream_retry.DOWN_RETRY_WINDOW_SECONDS + 1)
    monkeypatch.setattr(state, "utc_now", lambda: later)
    answer, _statuses = await _send(Upstream(httpx.ConnectError))
    assert isinstance(answer, InboundRefusal) and (answer.http_status, answer.reason) == (503, REASON_MODEL_GATEWAY_DOWN)
    assert answer.headers == {"x-should-retry": "false"}
