"""An upstream body the test scripts chunk by chunk, relayed without the route, the database or a socket."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from app.services.model_gateway.inbound import relay as relay_module
from app.services.model_gateway.inbound.anthropic_stream import Observation, SseRelay
from app.services.model_gateway.inbound.responses_stream import ResponsesSseRelay

ENTRY = SimpleNamespace(alias="public-alias", model_group="group", served_model_ids=frozenset())
# A script item: the upstream stays silent until the read is cancelled.
SILENCE = object()


def sse(payload: dict[str, Any]) -> bytes:
    return f"event: {payload['type']}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n".encode()


MESSAGE_START = sse({"type": "message_start", "message": {
    "id": "msg_1", "model": "group", "usage": {"input_tokens": 10, "output_tokens": 1}}})
TEXT_DELTA = sse({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "partial"}})
MESSAGE_DELTA = sse({"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 7}})
MESSAGE_STOP = sse({"type": "message_stop"})

CREATED = sse({"type": "response.created", "response": {"id": "resp_1", "model": "group"}})
OUTPUT_DELTA = sse({"type": "response.output_text.delta", "delta": "partial"})
USAGE = {"input_tokens": 12, "output_tokens": 5}
RECORDED_USAGE = {"input_tokens": 12, "output_tokens": 5}


class ScriptedStream(httpx.AsyncByteStream):
    def __init__(self, *script: Any) -> None:
        self._script = script
        self.waiting = asyncio.Event()
        self.reading = False
        self.closed = False
        self.closed_while_reading = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for item in self._script:
            if item is SILENCE:
                self.reading = True
                self.waiting.set()
                try:
                    await asyncio.Event().wait()
                finally:
                    self.reading = False
            elif isinstance(item, Exception):
                raise item
            else:
                yield item

    async def aclose(self) -> None:
        self.closed_while_reading = self.closed_while_reading or self.reading
        self.closed = True


class RecordingClient:
    def __init__(self) -> None:
        self.closed = False

    async def aclose(self) -> None:
        # A real checkpoint: an unshielded cleanup is cancelled here a second time.
        await asyncio.sleep(0)
        self.closed = True


class Call:
    def __init__(self, records: list[SimpleNamespace], *script: Any) -> None:
        self.records = records
        self.stream = ScriptedStream(*script)
        self.client = RecordingClient()
        self.observation = Observation()
        self.response = httpx.Response(200, stream=self.stream, headers={"request-id": "req_1"})

    @staticmethod
    def _make_record(observation: Observation, request_id: str, duration_ms: int, refused: str) -> SimpleNamespace:
        return SimpleNamespace(observation=observation, request_id=request_id, refused_reason=refused)

    async def relay(self, *, responses: bool = False) -> Any:
        kind = ResponsesSseRelay if responses else SseRelay
        return await relay_module.relay_stream(
            self.response, self.client, kind(entry=ENTRY, observation=self.observation),
            started=time.perf_counter(), make_record=self._make_record)

    async def relay_json(self) -> Any:
        return await relay_module.relay_json(
            self.response, self.client, self.observation, entry=ENTRY, started=time.perf_counter(),
            make_record=self._make_record)

    async def body(self, *, responses: bool = False) -> bytes:
        answer = await self.relay(responses=responses)
        assert answer.status_code == 200
        return b"".join([piece async for piece in answer.body_iterator])

    def assert_settled_once(self) -> SimpleNamespace:
        assert self.stream.closed and self.client.closed
        assert not self.stream.closed_while_reading
        [record] = self.records
        return record


@pytest.fixture
def upstream_call(monkeypatch):
    records: list[SimpleNamespace] = []

    async def record(item: SimpleNamespace) -> bool:
        await asyncio.sleep(0)
        records.append(item)
        return True

    monkeypatch.setattr(relay_module, "record_gateway_call", record)
    return lambda *script: Call(records, *script)


def events(body: bytes) -> list[dict[str, Any]]:
    return [json.loads(line[6:]) for line in body.decode().split("\n") if line.startswith("data: ")]
