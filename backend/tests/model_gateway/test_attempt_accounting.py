"""Delivery of one server-owned receipt can be repeated without charging twice."""

from dataclasses import replace

import httpx
from sqlalchemy import select

from app.models import TurnTrace, UsageEvent
from app.services.model_gateway.inbound import relay, transcript

from .inbound_gateway_support import gateway_setup  # noqa: F401
from .test_inbound_anthropic_gateway import ROUTE, _request_body


async def test_duplicate_finalization_records_one_charge_and_trace(client, db, gateway_setup, monkeypatch):  # noqa: F811
    _, build = gateway_setup
    captured = []

    async def record(receipt):
        captured.append(receipt)
        return await transcript.record_gateway_call(receipt)

    monkeypatch.setattr(relay, "record_gateway_call", record)
    response = await client.post(ROUTE, json=_request_body(), headers=await build())
    assert response.status_code == 200
    [receipt] = captured
    assert await transcript.record_gateway_call(replace(receipt))
    for model in (UsageEvent, TurnTrace):
        rows = (await db.scalars(select(model).where(model.session_id == receipt.session_id))).all()
        assert len(rows) == 1


async def test_ambiguous_read_is_never_advertised_as_retryable():
    refusal = relay._read_failure(httpx.ReadTimeout("timeout"), {"x-should-retry": "true"})
    assert refusal.headers["x-should-retry"] == "false"
