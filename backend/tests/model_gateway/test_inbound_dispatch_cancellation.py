"""A call cancelled before the response headers is closed, never repeated, and recorded once if it may be charged."""

from __future__ import annotations

import asyncio
from decimal import Decimal

import httpcore
import httpx
import pytest
from sqlalchemy import select

from app.models import TurnTrace, UsageEvent
from app.services.model_gateway import upstream_retry
from app.services.model_gateway.health import state
from app.services.model_gateway.inbound import upstream as inbound_upstream
from app.services.model_gateway.inbound.charge_state import ChargeState
from app.services.model_gateway.inbound.unanswered import dispatch_model_call

from .inbound_gateway_support import gateway_setup  # noqa: F401 - fixture
from .test_inbound_ambiguous_dispatch import ROUTES


@pytest.fixture(autouse=True)
def healthy():
    state.forget_all()
    yield
    state.forget_all()


class Upstream(httpx.AsyncBaseTransport):
    def __init__(self, status: int | None = None) -> None:
        self.status = status
        self.reached = asyncio.Event()
        self.sent = 0
        self.closed = 0

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.sent += 1
        if self.status is not None:
            return httpx.Response(self.status, json={})
        self.reached.set()
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    async def aclose(self) -> None:
        self.closed += 1


async def _cancelled(task: asyncio.Task, reached: asyncio.Event) -> None:
    await asyncio.wait_for(reached.wait(), 10)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def _start(client, build, monkeypatch, route: str, upstream: Upstream) -> asyncio.Task:
    monkeypatch.setattr(inbound_upstream, "upstream_transport", lambda: upstream)
    path, body = ROUTES[route]
    return asyncio.create_task(client.post(path, json=body(), headers=await build()))


@pytest.mark.parametrize("route", ROUTES)
async def test_leaving_a_sent_call_records_one_unknown_charge(client, db, gateway_setup, monkeypatch, route):  # noqa: F811
    upstream = Upstream()
    await _cancelled(await _start(client, gateway_setup[1], monkeypatch, route, upstream), upstream.reached)

    assert (upstream.sent, upstream.closed) == (1, 1)
    [usage] = (await db.scalars(select(UsageEvent))).all()
    assert (usage.cost, usage.cost_status) == (Decimal("0"), "cost_unknown")
    [trace] = (await db.scalars(select(TurnTrace))).all()
    assert trace.usage_json["refused_reason"] == "relay_aborted"


@pytest.mark.parametrize("route", ROUTES)
async def test_leaving_between_retries_ends_them_without_a_charge(client, db, gateway_setup, monkeypatch, route):  # noqa: F811
    waiting = asyncio.Event()

    async def sleep(_seconds: float) -> None:
        waiting.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(upstream_retry, "sleep", sleep)
    upstream = Upstream(503)
    await _cancelled(await _start(client, gateway_setup[1], monkeypatch, route, upstream), waiting)

    assert (upstream.sent, upstream.closed) == (1, 1)
    assert (await db.scalars(select(UsageEvent))).all() == []


@pytest.fixture
def dispatch(monkeypatch):
    from app.services.model_gateway.inbound import unanswered

    records: list[tuple[str, str]] = []
    writing, finish = asyncio.Event(), asyncio.Event()

    async def record(item: tuple[str, str]) -> bool:
        writing.set()
        await finish.wait()
        records.append(item)
        return True

    monkeypatch.setattr(unanswered, "record_gateway_call", record)

    def start(transport: httpx.AsyncBaseTransport, received=None) -> asyncio.Task:
        async def ignore(_status: int) -> None:
            return None

        client = httpx.AsyncClient(base_url="http://litellm.test", transport=transport)
        return asyncio.create_task(dispatch_model_call(
            client, path="/v1/messages", body=b"{}", headers={}, received=received or ignore, started=0.0,
            make_record=lambda _observation, request_id, _ms, reason: (request_id, reason)))

    start.records, start.writing, start.finish = records, writing, finish
    return start


@pytest.mark.parametrize("failing_close", [False, True])
async def test_a_second_cancellation_neither_loses_nor_repeats_the_record(dispatch, failing_close):
    class Transport(Upstream):
        async def aclose(self) -> None:
            await super().aclose()
            if failing_close:
                raise OSError("close failed")

    upstream = Transport()
    task = dispatch(upstream)
    await upstream.reached.wait()
    task.cancel()
    await dispatch.writing.wait()
    task.cancel()
    await asyncio.sleep(0)
    dispatch.finish.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert upstream.closed == 1 and dispatch.records == [("", "relay_aborted")]


async def test_leaving_while_a_failed_call_is_recorded_keeps_that_one_record(dispatch):
    task = dispatch(Upstream(504))
    await dispatch.writing.wait()
    task.cancel()
    await asyncio.sleep(0)
    dispatch.finish.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert dispatch.records == [("", "upstream_status_504")]


@pytest.mark.parametrize(("status", "expected"), [(200, [("", "relay_aborted")]), (400, [])])
async def test_leaving_once_the_status_is_known_is_charged_by_that_status(dispatch, status, expected):
    known = asyncio.Event()

    async def received(_status: int) -> None:
        known.set()
        await asyncio.Event().wait()

    dispatch.finish.set()
    await _cancelled(dispatch(Upstream(status), received), known)
    assert dispatch.records == expected


class Wire(httpcore.AsyncNetworkBackend, httpcore.AsyncNetworkStream):
    def __init__(self, *, connects: bool) -> None:
        self.connects = connects
        self.waiting = asyncio.Event()

    async def _silence(self):
        self.waiting.set()
        await asyncio.Event().wait()

    async def connect_tcp(self, *args, **kwargs):
        return self if self.connects else await self._silence()

    async def read(self, *args, **kwargs):
        return await self._silence()

    async def write(self, *args, **kwargs) -> None:
        return None

    async def aclose(self) -> None:
        return None

    def get_extra_info(self, _info: str):
        return None


@pytest.mark.parametrize(("connects", "proxy", "charged"), [
    (False, None, False), (True, None, True), (True, "http://proxy.test", False),
], ids=["connecting", "sent", "opening-the-proxy-tunnel"])
async def test_only_a_request_that_left_may_be_charged(connects, proxy, charged):
    wire, charge = Wire(connects=connects), ChargeState()
    charge.begin()
    async with httpcore.AsyncConnectionPool(
        network_backend=wire, proxy=httpcore.Proxy(proxy) if proxy else None
    ) as pool:
        await _cancelled(asyncio.create_task(
            pool.request("POST", "https://litellm.test/" if proxy else "http://litellm.test/",
                         extensions={"trace": charge.trace})), wire.waiting)
    assert charge.possible is charged
