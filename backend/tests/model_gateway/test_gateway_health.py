from __future__ import annotations

from datetime import timedelta

import httpx
import pytest

from app.services.model_gateway import health
from app.services.model_gateway.health import probe, state

ORIGIN = "http://litellm.test:4000"


@pytest.fixture(autouse=True)
def _fresh_state():
    state.forget_all()
    yield
    state.forget_all()


def test_three_calls_that_never_reached_litellm_mark_it_down_and_one_answer_brings_it_back():
    for _ in range(state.DOWN_AFTER_TRANSPORT_FAILURES - 1):
        state.record_transport_failure(ORIGIN, "gateway_unreachable", "upstream_unreachable")
    assert state.state_of(ORIGIN) == state.STATE_UNKNOWN
    state.record_transport_failure(ORIGIN, "gateway_unreachable", "upstream_unreachable")
    assert state.is_down(ORIGIN)
    seen = state.snapshot(ORIGIN)
    assert seen["down_since"] and seen["last_failure"]["reason"] == "upstream_unreachable"

    state.record_success(ORIGIN)
    assert state.state_of(ORIGIN) == state.STATE_UP


def test_a_provider_error_behind_litellm_degrades_and_expires(monkeypatch):
    state.record_success(ORIGIN)
    state.record_provider_error(ORIGIN, "gateway_rate_limited", "upstream_status_429", 429)
    assert state.state_of(ORIGIN) == state.STATE_DEGRADED
    assert state.snapshot(ORIGIN)["last_failure"]["http_status"] == 429

    later = state.utc_now() + timedelta(seconds=state.DEGRADED_SECONDS + 1)
    monkeypatch.setattr(state, "utc_now", lambda: later)
    assert state.state_of(ORIGIN) == state.STATE_UP


def test_one_failed_probe_is_down_and_one_answered_probe_is_up():
    state.record_probe(ORIGIN, ok=False, state="gateway_unreachable")
    assert state.is_down(ORIGIN)
    assert state.snapshot(ORIGIN)["last_failure"]["reason"] == state.REASON_PROBE_UNREACHABLE
    state.record_probe(ORIGIN, ok=True)
    assert state.state_of(ORIGIN) == state.STATE_UP


def _client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.mark.asyncio
async def test_the_probe_asks_the_bundled_litellm_for_its_liveliness(monkeypatch):
    monkeypatch.setenv("OCTRYX_BUNDLED_LITELLM_URL", ORIGIN)
    asked: list[str] = []

    def alive(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.path)
        return httpx.Response(200, json={"status": "ok"})

    async with _client(alive) as client:
        assert await probe.probe_once(client) is True
    assert asked == [probe.LIVELINESS_PATH]
    assert health.health_check()["status"] == "ok"


@pytest.mark.asyncio
async def test_an_unreachable_bundled_litellm_is_an_error_component_of_the_health_endpoint(monkeypatch):
    monkeypatch.setenv("OCTRYX_BUNDLED_LITELLM_URL", ORIGIN)

    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    async with _client(refused) as client:
        assert await probe.probe_once(client) is False
    check = health.health_check()
    assert (check["status"], check["state"], check["error"]) == ("error", "down", state.REASON_PROBE_UNREACHABLE)


@pytest.mark.asyncio
async def test_without_a_bundled_litellm_nothing_is_probed_or_reported(monkeypatch):
    monkeypatch.delenv("OCTRYX_BUNDLED_LITELLM_URL", raising=False)
    async with _client(lambda request: httpx.Response(200)) as client:
        assert await probe.probe_once(client) is None
    assert health.health_check() is None
