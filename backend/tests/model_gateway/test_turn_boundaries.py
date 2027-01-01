"""A send belongs to the attempt that reserved it, and only a failure known to be unsent opens another one."""

import asyncio
import time

import httpx
import pytest

from app.agent.runtime.runtime_chat import chat_with_runtime_fallback
from app.agent.runtime.runtime_fallback import RuntimeFallbackError
from app.services.model_dispatch.turn import model_turn
from app.services.model_gateway.upstream_retry import RETRY_TRANSPORT_ERRORS, parse_retry_after
from tests.model_gateway.conftest import MESSAGES, FakeLiteLLMGateway, chat_body, gateway_runtime

pytestmark = pytest.mark.usefixtures("platform_model_call")

CHAT = "/chat/completions"


def wire(build, handler):
    return build(FakeLiteLLMGateway(), transport=httpx.MockTransport(handler)).client


async def dispatch(build, handler, *, targets=2):
    runtimes = [gateway_runtime(target_id=f"t{i}", priority=i) for i in range(1, targets + 1)]
    return await chat_with_runtime_fallback(
        runtimes, messages=MESSAGES, tools=None, request_timeout_seconds=5,
        get_provider_func=lambda **_: build(FakeLiteLLMGateway(), transport=httpx.MockTransport(handler)))


async def _late_send(client, gate):
    await gate.wait()
    return await client._sent("POST", CHAT, content=b"{}")


async def test_a_late_sender_cannot_take_the_next_attempts_reservation(build_gateway_client):
    seen, gate = [], asyncio.Event()

    async def send(request):
        seen.append(request.method)
        return httpx.Response(200, json=chat_body())

    client = wire(build_gateway_client, send)
    with model_turn(5) as turn:
        turn.begin()
        late = asyncio.create_task(_late_send(client, gate))
        await asyncio.sleep(0)
        turn.finish()
        turn.begin()
        gate.set()
        with pytest.raises(TimeoutError):
            await late
        assert seen == []
        response = await client._sent("POST", CHAT, content=b"{}")
    assert response.status_code == 200
    assert (seen, turn.attempts) == (["POST"], 2)


async def test_a_settled_reservation_is_not_replaced_by_its_late_sender(build_gateway_client):
    seen = []

    async def send(request):
        seen.append(request.method)
        return httpx.Response(200, json=chat_body())

    client = wire(build_gateway_client, send)
    with model_turn(5) as turn:
        turn.begin()
        turn.finish()
        with pytest.raises(TimeoutError):
            await client._sent("POST", CHAT, content=b"{}")
    assert (seen, turn.attempts) == ([], 1)


@pytest.mark.parametrize("end", ["expired", "closed"])
async def test_an_ended_turn_sends_nothing_on_its_unsent_reservation(build_gateway_client, end):
    seen = []

    async def send(request):
        seen.append(request.method)
        return httpx.Response(200, json=chat_body())

    client = wire(build_gateway_client, send)
    with model_turn(5) as turn:
        turn.begin()
        if end == "expired":
            turn.deadline = time.monotonic()
        else:
            turn.closed = True
        with pytest.raises(TimeoutError):
            await client._sent("POST", CHAT, content=b"{}")
    assert seen == []
    assert list(turn.settlements.values()) == ["not_served"]


@pytest.mark.parametrize("answer", [429, httpx.ConnectError])
async def test_a_late_answer_cannot_reopen_an_attempt_settled_as_unknown(build_gateway_client, answer):
    sent, gate = asyncio.Event(), asyncio.Event()

    async def send(request):
        sent.set()
        await gate.wait()
        if answer == 429:
            return httpx.Response(429, headers={"Retry-After": "100"})
        raise answer("late", request=request)

    client = wire(build_gateway_client, send)
    with model_turn(5) as turn:
        turn.begin()
        late = asyncio.create_task(client._sent("POST", CHAT, content=b"{}"))
        await sent.wait()
        turn.finish()
        gate.set()
        await asyncio.gather(late, return_exceptions=True)
        assert not turn.permits()
    assert list(turn.settlements.values()) == ["unknown"]


@pytest.mark.parametrize("failure", [httpx.PoolTimeout, httpx.ProxyError, httpx.UnsupportedProtocol])
async def test_a_failure_before_submission_still_reaches_the_fallback(build_gateway_client, failure):
    seen = []

    async def send(request):
        seen.append(request.method)
        if len(seen) == 1:
            raise failure("unsent", request=request)
        return httpx.Response(200, json=chat_body())

    _, _, attempts = await dispatch(build_gateway_client, send)
    assert [attempt["cost_state"] for attempt in attempts] == ["not_served", "served"]
    assert seen == ["POST", "POST"]
    # The wire retry shared with the inbound door stays as it was.
    assert failure not in RETRY_TRANSPORT_ERRORS


@pytest.mark.parametrize("failure", [httpx.ReadTimeout, httpx.ReadError, httpx.WriteTimeout, httpx.WriteError,
                                     httpx.RemoteProtocolError])
async def test_an_ambiguous_submission_is_sent_once(build_gateway_client, failure):
    seen = []

    async def send(request):
        seen.append(request.method)
        raise failure("ambiguous", request=request)

    with pytest.raises(RuntimeFallbackError) as error:
        await dispatch(build_gateway_client, send)
    assert seen == ["POST"]
    [attempt] = [item for item in error.value.runtime_attempts if item.get("status") == "error"]
    assert (attempt["cost_state"], attempt["retry_decision"]) == ("unknown", "final_error")


async def test_a_catalog_read_is_retried_while_the_last_attempt_is_reserved(build_gateway_client):
    seen = []

    async def send(request):
        seen.append(request.method)
        return httpx.Response(503 if len(seen) == 1 else 200, json={"data": []})

    client = wire(build_gateway_client, send)
    with model_turn(5, max_attempts=1) as turn:
        turn.begin()
        response = await client._sent("GET", "/models", content=None)
    assert response.status_code == 200
    assert (seen, turn.attempts) == (["GET", "GET"], 1)


async def test_a_catalog_read_retry_still_ends_with_the_turn(build_gateway_client):
    seen = []

    async def send(request):
        seen.append(request.method)
        return httpx.Response(503, headers={"Retry-After": "3"})

    client = wire(build_gateway_client, send)
    with model_turn(2) as turn:
        turn.begin()
        response = await client._sent("GET", "/models", content=None)
    assert response.status_code == 503
    assert seen == ["GET"]


def test_a_retry_after_with_a_non_ascii_digit_is_ignored():
    assert parse_retry_after("\u00b2") is None


async def test_turns_in_one_task_do_not_share_a_reservation(build_gateway_client):
    seen = []

    async def send(request):
        seen.append(request.method)
        return httpx.Response(200, json=chat_body())

    client = wire(build_gateway_client, send)
    for _ in range(2):
        with model_turn(5) as turn:
            await client._sent("POST", CHAT, content=b"{}")
        assert turn.attempts == 1
    assert seen == ["POST", "POST"]
