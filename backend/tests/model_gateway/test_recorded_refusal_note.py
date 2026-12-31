"""``recorded`` hands every answer to the note its gateway handler names, after the content record is written."""

from __future__ import annotations

import inspect
from types import SimpleNamespace

import pytest

from app.services.content_routing.gateway_outcome import GatewayOutcome, gateway_outcome, recorded
from app.services.gateway_requests import codex_seat, openai_service, seat, service
from app.services.model_gateway.inbound.refusal_note import note_refusal

HANDLERS = (service.handle_messages, service.handle_count_tokens, seat.handle_seat_messages,
            seat.handle_seat_count_tokens, codex_seat.handle_codex_seat_responses, openai_service.handle_responses)


@pytest.fixture
def order(monkeypatch) -> list:
    calls: list = []
    monkeypatch.setattr(GatewayOutcome, "write", lambda _self: calls.append("record"))
    return calls


def _noting(calls: list):
    async def note(session_id, response, *, route=""):
        calls.append((session_id, response, route))

    return note


async def test_the_note_gets_the_bound_session_and_route_after_the_record(order):
    @recorded(note=_noting(order))
    async def handler(request, _db):
        gateway_outcome(request).bind(route="seat", workspace_id="ws", session_id="s-1", user_id="u")
        return "answer"

    assert await handler(SimpleNamespace(state=SimpleNamespace()), None) == "answer"
    assert order == ["record", ("s-1", "answer", "seat")]


async def test_a_handler_that_raises_is_recorded_and_not_noted(order):
    @recorded(note=_noting(order))
    async def handler(_request, _db):
        raise RuntimeError("no answer")

    with pytest.raises(RuntimeError, match="no answer"):
        await handler(SimpleNamespace(state=SimpleNamespace()), None)
    assert order == ["record"]


def test_the_note_is_required():
    with pytest.raises(TypeError):
        recorded()


@pytest.mark.parametrize("handler", HANDLERS, ids=lambda handler: handler.__name__)
def test_every_gateway_handler_names_the_refusal_note(handler):
    assert inspect.getclosurevars(handler).nonlocals["note"] is note_refusal
