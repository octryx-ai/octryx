"""A call the client leaves is closed and accounted for once, wherever it was when the client left."""

from __future__ import annotations

import asyncio

import anyio
import pytest

from .streaming_relay_support import (  # noqa: F401
    MESSAGE_DELTA,
    MESSAGE_START,
    MESSAGE_STOP,
    SILENCE,
    TEXT_DELTA,
    upstream_call,
)

SCOPE = {"type": "http", "asgi": {"spec_version": "2.4"}}
OLD_SCOPE = {"type": "http", "asgi": {"spec_version": "2.3"}}


async def _never() -> dict:
    await asyncio.Event().wait()
    return {}


async def _cancel_when_silent(call, start) -> None:
    async with anyio.create_task_group() as group:
        group.start_soon(start)
        await call.stream.waiting.wait()
        group.cancel_scope.cancel()


async def test_leaving_before_the_first_event_closes_and_records_the_call(upstream_call):  # noqa: F811
    call = upstream_call(SILENCE)
    await _cancel_when_silent(call, call.relay)
    assert call.assert_settled_once().refused_reason == "relay_aborted"


async def test_leaving_a_json_call_closes_and_records_the_call(upstream_call):  # noqa: F811
    call = upstream_call(b'{"model": ', SILENCE)
    await _cancel_when_silent(call, call.relay_json)
    assert call.assert_settled_once().refused_reason == "relay_aborted"


async def test_leaving_before_the_response_starts_closes_and_records_the_call(upstream_call):  # noqa: F811
    call = upstream_call(MESSAGE_START, TEXT_DELTA)
    response = await call.relay()

    async def send(message: dict) -> None:
        raise OSError("connection lost")

    with pytest.raises(Exception):  # noqa: B017 - the server's own disconnect type
        await response(SCOPE, _never, send)
    record = call.assert_settled_once()
    assert record.observation.usage == {"input_tokens": 10, "output_tokens": 1}


async def test_leaving_while_a_piece_is_sent_settles_before_the_response_returns(upstream_call):  # noqa: F811
    call = upstream_call(MESSAGE_START, TEXT_DELTA, MESSAGE_DELTA, MESSAGE_STOP)
    response = await call.relay()

    async def send(message: dict) -> None:
        if message["type"] == "http.response.body":
            raise OSError("connection lost")

    with pytest.raises(Exception):  # noqa: B017 - the server's own disconnect type
        await response(SCOPE, _never, send)
    assert call.assert_settled_once().observation.stream_completed is False


async def test_leaving_during_a_silent_read_ends_the_read_before_the_close(upstream_call):  # noqa: F811
    call = upstream_call(MESSAGE_START, TEXT_DELTA, SILENCE)
    response = await call.relay()
    sent: list[bytes] = []

    async def send(message: dict) -> None:
        sent.append(message.get("body", b""))

    async def receive() -> dict:
        await call.stream.waiting.wait()
        return {"type": "http.disconnect"}

    await response(OLD_SCOPE, receive, send)
    record = call.assert_settled_once()
    assert TEXT_DELTA in sent
    assert (record.observation.text, record.observation.stream_completed) == ("partial", False)
