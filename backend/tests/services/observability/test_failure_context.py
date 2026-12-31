"""A long ASGI trace must not hide the actual failure or its correlation ID."""

import json
import logging
from types import SimpleNamespace

import pytest
from starlette.requests import Request

from app.api.routes.agent_gateway._agent_gateway_http import _bounded_json
from app.middleware.context.request_context import RequestContextMiddleware
from app.services.observability.logging import JsonLogFormatter
from app.services.request_context import get_current_request_id


def test_nested_failure_types_survive_truncation():
    cause = TimeoutError("private message")
    failure = RuntimeError("wrapper")
    failure.__cause__ = cause
    group = ExceptionGroup("x" * 5000, [ExceptionGroup("nested", [failure]), ValueError("bad")])
    record = logging.LogRecord("test", logging.ERROR, "", 1, "failed", (), (type(group), group, None))
    payload = json.loads(JsonLogFormatter().format(record))
    assert len(payload["exception"]) < 4100
    assert payload["failure_types"] == ["RuntimeError", "TimeoutError", "ValueError"]


@pytest.mark.asyncio
@pytest.mark.parametrize("streaming", [False, True])
async def test_request_failure_keeps_only_template_and_id(caplog, streaming):
    request = Request({"type": "http", "headers": [(b"x-request-id", b"check-123")],
                       "path": "/items/private-value", "route": SimpleNamespace(path="/items/{key}")})
    previous = get_current_request_id()

    async def emit(event):
        assert get_current_request_id() == "check-123"

    async def fail(scope, receive, send):
        if streaming:
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"first", "more_body": True})
        raise LookupError("private-value")

    with pytest.raises(LookupError):
        await RequestContextMiddleware(fail)(request.scope, request.receive, emit)
    assert get_current_request_id() == previous
    row = json.loads(JsonLogFormatter().format(caplog.records[-1]))
    assert row["metadata"]["correlation_id"] == "check-123"
    assert row["metadata"]["route_template"] == "/items/{key}"
    assert row["metadata"]["failure_types"] == ["LookupError"]
    assert "private-value" not in str(row)


@pytest.mark.asyncio
async def test_disconnect_does_not_dispatch_a_partial_tool_result():
    events = iter([{"type": "http.request", "body": b"{}", "more_body": True}, {"type": "http.disconnect"}])

    async def receive():
        return next(events)

    request = Request({"type": "http", "headers": []}, receive=receive)
    assert await _bounded_json(request, 128) == ("request_disconnected", 499)
