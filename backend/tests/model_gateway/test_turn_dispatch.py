"""Provider retries, transport retries and alias changes share a single model turn."""

import asyncio

import httpx
import pytest

from app.agent.runtime.runtime_chat import chat_with_runtime_fallback
from app.agent.runtime.runtime_fallback import RuntimeFallbackError
from app.services.model_gateway.health import state
from tests.model_gateway.conftest import MESSAGES, FakeLiteLLMGateway, backup_runtime, chat_body, gateway_runtime

pytestmark = pytest.mark.usefixtures("platform_model_call")


class Partial(httpx.AsyncByteStream):
    async def __aiter__(self):
        yield b"{"
        raise httpx.ReadTimeout("read failed")


async def dispatch(build, handler, *, seconds=1, targets=2):
    state.forget_all()
    try:
        return await chat_with_runtime_fallback(
            [gateway_runtime()] + [backup_runtime() for _ in range(targets - 1)],
            messages=MESSAGES,
            tools=None,
            request_timeout_seconds=seconds,
            get_provider_func=lambda **_: build(FakeLiteLLMGateway(), transport=httpx.MockTransport(handler)),
        )
    finally:
        state.forget_all()


async def test_incomplete_answer_never_reaches_a_fallback_or_a_retry(build_gateway_client):
    seen = []

    async def send(request):
        seen.append(request.method)
        return httpx.Response(200, stream=Partial())

    with pytest.raises(RuntimeFallbackError) as error:
        await dispatch(build_gateway_client, send)
    assert seen == ["POST"]
    assert error.value.runtime_attempts[0]["retry_decision"] == "final_error"
    assert error.value.runtime_attempts[0]["cost_state"] == "unknown"


async def test_outer_timeout_cannot_restart_with_a_fresh_deadline(build_gateway_client):
    seen = []

    async def send(request):
        seen.append(request.method)
        await asyncio.sleep(1)
        raise AssertionError

    with pytest.raises(RuntimeFallbackError):
        await dispatch(build_gateway_client, send, seconds=0.05, targets=1)
    assert seen == ["POST"]


async def test_rate_limit_then_success_records_both_wire_attempts(build_gateway_client):
    seen = []

    async def send(request):
        seen.append(request.method)
        if len(seen) == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(200, json=chat_body())

    _, _, attempts = await dispatch(build_gateway_client, send)
    assert seen == ["POST", "POST"]
    assert attempts[-1]["model_attempt"] == 2
    assert attempts[-1]["turn_id"] != attempts[-1]["model_attempt_id"]


async def test_wire_limit_survives_nested_retry_loops(build_gateway_client):
    from app.services.model_dispatch.turn import model_turn

    seen = []

    async def send(request):
        seen.append(request.method)
        return httpx.Response(429, headers={"Retry-After": "0"})

    with model_turn(3, max_attempts=2) as turn, pytest.raises(RuntimeFallbackError):
        await dispatch(build_gateway_client, send)
    assert seen == ["POST", "POST"]
    assert list(turn.settlements.values()) == ["not_served", "not_served"]


async def test_cancellation_closes_one_unknown_attempt(build_gateway_client):
    from app.services.model_dispatch.turn import current_turn, model_turn

    async def send(request):
        raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError), model_turn(1) as turn:
        await dispatch(build_gateway_client, send)
    assert current_turn() is None
    assert list(turn.settlements.values()) == ["unknown"]


async def test_nested_turn_can_only_tighten_limits(build_gateway_client):
    from app.services.model_dispatch.turn import model_turn

    requests = []

    async def send(request):
        requests.append(request.method)
        return httpx.Response(429, headers={"Retry-After": "0"})

    with model_turn(100, max_attempts=5) as outer, model_turn(2, max_attempts=1) as inner:
        with pytest.raises(RuntimeFallbackError):
            await dispatch(build_gateway_client, send)
        assert inner is outer and outer.remaining() <= 2
    assert requests == ["POST"]


async def test_separate_transport_calls_cannot_reuse_a_reserved_attempt(build_gateway_client):
    from app.services.model_dispatch.turn import model_turn

    seen = []

    async def send(request):
        seen.append(request.method)
        return httpx.Response(429, headers={"Retry-After": "100"})

    client = build_gateway_client(FakeLiteLLMGateway(), transport=httpx.MockTransport(send))
    with model_turn(5, max_attempts=1) as turn:
        turn.begin()
        await client.client._sent("POST", "/chat/completions", content=b"{}")
        with pytest.raises(TimeoutError):
            await client.client._sent("POST", "/chat/completions", content=b"{}")
    assert seen == ["POST"]


async def test_inherited_turn_is_closed_when_owner_returns(build_gateway_client):
    from app.services.model_dispatch.turn import model_turn

    ready = asyncio.Event()
    sent = []

    async def send(request):
        sent.append(request.method)
        return httpx.Response(200, json=chat_body())

    async def delayed():
        await ready.wait()
        await dispatch(build_gateway_client, send)

    with model_turn(5):
        child = asyncio.create_task(delayed())
    ready.set()
    with pytest.raises(RuntimeFallbackError):
        await child
    assert not sent


async def test_rejected_nested_call_cannot_settle_the_owners_inflight_attempt(build_gateway_client):
    from app.services.model_dispatch.turn import model_turn

    seen = []

    async def send(request):
        seen.append(request.method)
        if len(seen) == 1:
            with pytest.raises(RuntimeFallbackError):
                await dispatch(build_gateway_client, send)
        return httpx.Response(200, json=chat_body())

    with model_turn(5) as turn:
        await dispatch(build_gateway_client, send)
    assert seen == ["POST"]
    assert list(turn.settlements.values()) == ["served"]
