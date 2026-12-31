"""After the first byte a failed stream says so, is never retried here, and keeps the usage it was billed for."""

from __future__ import annotations

import httpx
import pytest

from app.services.model_gateway.health import state
from app.services.model_gateway.inbound.refusals import InboundRefusal
from app.services.model_gateway.inbound.sse_framing import sse_event_fields
from app.services.model_gateway.inbound.upstream import MESSAGES_PATH, send_upstream
from app.services.run_records.summary import OUTCOME_FAILED, turn_outcome

from .streaming_relay_support import (  # noqa: F401
    CREATED,
    MESSAGE_DELTA,
    MESSAGE_START,
    MESSAGE_STOP,
    OUTPUT_DELTA,
    RECORDED_USAGE,
    TEXT_DELTA,
    USAGE,
    ScriptedStream,
    events,
    sse,
    upstream_call,
)

CUTS = {
    "read-error": (httpx.ReadError("cut"),),
    "read-timeout": (httpx.ReadTimeout("silent"),),
    "clean-end": (),
    "end-inside-an-event": (b'event: content_block_delta\ndata: {"type": "content_block',),
}


def _assert_failed(observation) -> None:
    assert observation.stream_completed is False
    assert turn_outcome({}, {"upstream_error_type": observation.upstream_error_type}) == OUTCOME_FAILED


@pytest.mark.parametrize("cut", sorted(CUTS))
async def test_a_cut_anthropic_stream_ends_with_one_error_event(upstream_call, cut):  # noqa: F811
    call = upstream_call(MESSAGE_START, TEXT_DELTA, *CUTS[cut])
    received = events(await call.body())
    assert [event["type"] for event in received] == ["message_start", "content_block_delta", "error"]
    record = call.assert_settled_once()
    _assert_failed(record.observation)
    assert record.observation.usage["input_tokens"] == 10


@pytest.mark.parametrize("cut", sorted(CUTS))
async def test_a_cut_responses_stream_ends_with_one_failed_event(upstream_call, cut):  # noqa: F811
    call = upstream_call(CREATED, OUTPUT_DELTA, *CUTS[cut])
    received = events(await call.body(responses=True))
    assert [event["type"] for event in received] == [
        "response.created", "response.output_text.delta", "response.failed"]
    assert (received[-1]["response"]["id"], received[-1]["response"]["model"]) == ("resp_1", "public-alias")
    _assert_failed(call.assert_settled_once().observation)


async def test_a_read_error_after_the_answer_was_complete_is_no_failure(upstream_call):  # noqa: F811
    call = upstream_call(MESSAGE_START, TEXT_DELTA, MESSAGE_DELTA, MESSAGE_STOP, httpx.ReadError("late"))
    received = events(await call.body())
    assert received[-1]["type"] == "message_stop"
    observation = call.assert_settled_once().observation
    assert (observation.stream_completed, observation.upstream_error_type) == (True, "")


async def test_a_last_event_without_its_blank_line_still_completes_the_answer(upstream_call):  # noqa: F811
    call = upstream_call(MESSAGE_START, MESSAGE_DELTA, MESSAGE_STOP.rstrip())
    body = await call.body()
    assert body.endswith(b"\n\n") and events(body)[-1]["type"] == "message_stop"
    assert call.assert_settled_once().observation.stream_completed is True


async def test_nothing_follows_an_upstream_error_and_the_call_stays_failed(upstream_call):  # noqa: F811
    untyped = sse({"type": "error", "error": {"message": "internal detail"}})
    call = upstream_call(MESSAGE_START, TEXT_DELTA, untyped, MESSAGE_DELTA, MESSAGE_STOP)
    body = await call.body()
    assert [event["type"] for event in events(body)] == ["message_start", "content_block_delta", "error"]
    assert b"internal detail" not in body
    observation = call.assert_settled_once().observation
    _assert_failed(observation)
    assert observation.usage["output_tokens"] == 7


async def test_an_error_followed_by_response_failed_is_one_failure_with_its_usage(upstream_call):  # noqa: F811
    call = upstream_call(CREATED, sse({"type": "error", "code": "rate_limit_exceeded"}),
                         sse({"type": "response.failed", "response": {"usage": USAGE}}))
    received = events(await call.body(responses=True))
    assert [event["type"] for event in received] == ["response.created", "response.failed"]
    observation = call.assert_settled_once().observation
    assert (observation.upstream_error_type, observation.usage) == ("rate_limit_exceeded", RECORDED_USAGE)


UNNAMED = sse({"type": "response.created", "response": {"id": "resp_1"}})
FAILED = sse({"type": "response.failed", "response": {"usage": USAGE, "error": {"code": "server_error"}}})
BILLED_REFUSALS = {
    "created-by-another-model": (sse({"type": "response.created", "response": {"model": "other", "usage": USAGE}}),),
    "held-then-another-model": (UNNAMED, sse({"type": "response.completed",
                                              "response": {"model": "other", "usage": USAGE}})),
    "held-and-never-named": (UNNAMED, sse({"type": "response.completed", "response": {"usage": USAGE}})),
    "held-then-failed": (UNNAMED, FAILED),
    "faked-by-another-model": (OUTPUT_DELTA, sse({"type": "response.completed",
                                                 "response": {"model": "other", "usage": USAGE}})),
    "faked-then-failed": (OUTPUT_DELTA, FAILED),
}


@pytest.mark.parametrize("name", sorted(BILLED_REFUSALS))
async def test_a_refused_responses_stream_keeps_the_usage_it_was_billed(upstream_call, name):  # noqa: F811
    call = upstream_call(*BILLED_REFUSALS[name])
    answer = await call.relay(responses=True)
    assert answer.status_code == 502
    record = call.assert_settled_once()
    assert record.refused_reason and record.observation.usage == RECORDED_USAGE


@pytest.mark.parametrize("separator", ["\u2028", "\u2029", "\x85"])
async def test_a_unicode_line_separator_in_the_answer_keeps_the_event_whole(upstream_call, separator):  # noqa: F811
    completed = sse({"type": "response.completed", "response": {
        "model": "group", "usage": USAGE, "instructions": f"one{separator}two"}})
    call = upstream_call(CREATED, completed)
    received = events(await call.body(responses=True))
    assert received[-1]["response"]["model"] == "public-alias"
    assert call.assert_settled_once().observation.usage == RECORDED_USAGE


@pytest.mark.parametrize("ending", ["\n", "\r\n", "\r"])
def test_every_sse_line_ending_separates_fields(ending):
    raw = ending.join(["event: ping", "data: one", "data: two", "", ""]).encode()
    assert sse_event_fields(raw) == ("ping", "one\ntwo")


async def test_an_error_body_that_breaks_off_is_the_upstream_refusal_not_a_crash():
    state.forget_all()
    calls: list[httpx.Request] = []
    stream = ScriptedStream(b'{"error": ', httpx.ReadError("cut"))

    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(400, stream=stream)

    statuses: list[int] = []

    async def received(status: int) -> None:
        statuses.append(status)

    async with httpx.AsyncClient(base_url="http://litellm.test", transport=httpx.MockTransport(handle)) as client:
        answer = await send_upstream(client, path=MESSAGES_PATH, body=b"{}", headers={}, received=received)
    assert isinstance(answer, InboundRefusal)
    assert (answer.http_status, answer.reason) == (400, "upstream_status_400")
    assert (len(calls), statuses, stream.closed) == (1, [400], True)
