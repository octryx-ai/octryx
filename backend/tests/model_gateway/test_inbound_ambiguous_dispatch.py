"""A call that failed before its answer began is recorded, and not advertised for a retry, when it may be charged."""

from __future__ import annotations

import json
from decimal import Decimal
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select

from app.models import TurnTrace, UsageEvent
from app.services.model_gateway import upstream_retry
from app.services.model_gateway.health import state
from app.services.model_gateway.inbound import upstream as inbound_upstream
from app.services.model_gateway.inbound.transcript_cost import unanswered_cost

from .inbound_gateway_support import gateway_setup  # noqa: F401 - fixture
from .model_gateway_openai_responses_support import ROUTE as RESPONSES_ROUTE
from .model_gateway_openai_responses_support import _body as responses_body
from .streaming_relay_support import ScriptedStream
from .test_inbound_anthropic_gateway import ROUTE as MESSAGES_ROUTE
from .test_inbound_anthropic_gateway import _request_body as messages_body

ROUTES = {"messages": (MESSAGES_ROUTE, messages_body), "responses": (RESPONSES_ROUTE, responses_body)}
RETRY_HINTS = {"x-should-retry": "true", "retry-after": "1", "request-id": "req_failed"}


@pytest.fixture(autouse=True)
def no_waits(monkeypatch):
    async def sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr(upstream_retry, "sleep", sleep)
    state.forget_all()
    yield
    state.forget_all()


@pytest.fixture
def call(client, gateway_setup, monkeypatch):  # noqa: F811
    _, build = gateway_setup

    async def send(route: str, failure: int | type[httpx.TransportError], *, stream: bool = True, down: bool = False):
        sent: list[httpx.Request] = []

        def handle(request: httpx.Request) -> httpx.Response:
            sent.append(request)
            if isinstance(failure, int):
                return httpx.Response(failure, json={"error": {}}, headers=RETRY_HINTS)
            raise failure("upstream", request=request)

        monkeypatch.setattr(inbound_upstream, "upstream_transport", lambda: httpx.MockTransport(handle))
        path, body = ROUTES[route]
        headers = await build()
        if down:
            monkeypatch.setattr(state, "is_down", lambda _origin: True)
            monkeypatch.setattr(state, "down_for", lambda _origin: 0.0)
        return await client.post(path, json={**body(), "stream": stream}, headers=headers), sent

    return send


async def _rows(db, model):
    return (await db.scalars(select(model))).all()


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.parametrize("failure", [httpx.ReadTimeout, httpx.ReadError, httpx.RemoteProtocolError, 408, 500, 504])
async def test_a_possible_charge_is_recorded_once_and_not_retried(client, db, call, route, stream, failure):
    response, sent = await call(route, failure, stream=stream)

    assert response.status_code >= 400 and len(sent) == 1
    assert response.headers["x-should-retry"] == "false"
    assert "retry-after" not in response.headers
    assert "can be retried" not in response.text
    [usage] = await _rows(db, UsageEvent)
    assert (usage.cost, usage.cost_status, usage.tokens_in, usage.tokens_out) == (Decimal("0"), "cost_unknown", 0, 0)
    assert usage.request_id == ("req_failed" if isinstance(failure, int) else None)
    [trace] = await _rows(db, TurnTrace)
    assert trace.usage_json["refused_reason"] == response.headers["x-octryx-gateway-reason"]
    assert trace.usage_json["model_attempt_id"] == usage.id


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("failure", [httpx.ConnectError, httpx.PoolTimeout, 400, 401, 429, 502, 503, 529])
async def test_a_known_uncharged_refusal_is_not_recorded(client, db, call, route, failure):
    response, _sent = await call(route, failure)

    assert response.status_code >= 400
    assert response.headers.get("x-should-retry") != "false"
    assert await _rows(db, UsageEvent) == []
    assert await _rows(db, TurnTrace) == []


@pytest.mark.parametrize("route", ROUTES)
async def test_a_read_timeout_during_an_outage_does_not_invite_a_retry(client, db, call, route):
    response, sent = await call(route, httpx.ReadTimeout, down=True)

    assert response.headers["x-octryx-gateway-reason"] == inbound_upstream.REASON_MODEL_GATEWAY_DOWN
    assert len(sent) == 1 and response.headers["x-should-retry"] == "false"
    assert "retry-after" not in response.headers
    [usage] = await _rows(db, UsageEvent)
    assert usage.cost_status == "cost_unknown"


async def test_token_counting_is_never_charged_and_stays_retryable(client, db, gateway_setup, monkeypatch):  # noqa: F811
    _, build = gateway_setup
    monkeypatch.setattr(inbound_upstream, "upstream_transport", lambda: httpx.MockTransport(
        lambda _request: httpx.Response(504, content=json.dumps({}), headers=RETRY_HINTS)))

    response = await client.post(f"{MESSAGES_ROUTE}/count_tokens", json=messages_body(), headers=await build())

    assert response.status_code == 504 and response.headers["x-should-retry"] == "true"
    assert await _rows(db, UsageEvent) == []


@pytest.mark.parametrize("route", ROUTES)
async def test_a_read_timeout_after_the_headers_has_the_same_unknown_cost(client, db, gateway_setup, monkeypatch,  # noqa: F811
                                                                          route):
    _, build = gateway_setup
    monkeypatch.setattr(inbound_upstream, "upstream_transport", lambda: httpx.MockTransport(
        lambda _request: httpx.Response(200, stream=ScriptedStream(httpx.ReadTimeout("silent")))))
    path, body = ROUTES[route]

    response = await client.post(path, json=body(), headers=await build())

    assert response.status_code == 504 and response.headers["x-should-retry"] == "false"
    [usage] = await _rows(db, UsageEvent)
    assert (usage.cost, usage.cost_status) == (Decimal("0"), "cost_unknown")


@pytest.mark.parametrize(("free", "status"), [(True, "governed_free"), (False, "cost_unknown")])
def test_only_a_free_alias_has_a_known_cost_without_an_answer(free, status):
    entry = SimpleNamespace(cost=SimpleNamespace(source="source", governed_free=free))
    assert unanswered_cost(entry).cost_status == status
