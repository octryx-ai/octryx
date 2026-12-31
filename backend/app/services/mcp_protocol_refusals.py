"""Knowledge MCP transport guard: unusable messages are refused, and each POST 400 logs a fixed reason code.
Log values come from fixed vocabularies, never from the request."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.streamable_http_manager import RequestBodyLimitMiddleware
from mcp.shared.version import SUPPORTED_PROTOCOL_VERSIONS
from mcp.types import JSONRPCMessage, JSONRPCRequest
from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

BODY_UNREADABLE = "body_unreadable"
REQUEST_ID_INVALID = "request_id_invalid"
# What the SDK gets instead of a body it would answer with a 500 or accept as a notification: it refuses these itself,
# after its own header checks.
_REFUSED_BODIES = {BODY_UNREADABLE: b"", REQUEST_ID_INVALID: b"{}"}
_LOGGED_METHODS = frozenset({
    "initialize", "server/discover", "ping", "tools/list", "tools/call", "prompts/list", "prompts/get",
    "resources/list", "resources/read", "resources/templates/list", "resources/subscribe", "resources/unsubscribe",
    "completion/complete", "logging/setLevel", "subscriptions/listen",
    "notifications/initialized", "notifications/cancelled", "notifications/progress",
    "notifications/roots/list_changed",
})
_VERSION_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def read_body(body: bytes) -> tuple[Any, str | None]:
    if not body.strip():
        return None, "body_empty"
    try:
        return json.loads(body), None
    except json.JSONDecodeError:
        return None, "json_invalid"
    except (ValueError, RecursionError):  # not UTF-8, nested too deep, or an oversized number
        return None, BODY_UNREADABLE


def envelope_reason(message: Any) -> str | None:
    if isinstance(message, list):
        return "batch_unsupported"
    if not isinstance(message, dict):
        return "envelope_not_object"
    if message.get("jsonrpc") != "2.0":
        return "jsonrpc_version_invalid"
    method = message.get("method")
    if isinstance(method, str) and not method.startswith("notifications/") and "id" in message:
        request_id = message["id"]
        if isinstance(request_id, str) and re.search(r"[\ud800-\udfff]", request_id):
            return REQUEST_ID_INVALID
        if isinstance(request_id, bool) or not isinstance(request_id, int | str):
            return REQUEST_ID_INVALID
    return None


def method_label(message: Any) -> str:
    method = message.get("method") if isinstance(message, dict) else None
    if not isinstance(method, str):
        return "none"
    return method if method in _LOGGED_METHODS else "other"


def version_label(version: str | None) -> str:
    if version is None:
        return "absent"
    if version in SUPPORTED_PROTOCOL_VERSIONS:
        return "supported"
    if not _VERSION_DATE.fullmatch(version):
        return "malformed"
    return "newer" if version > max(SUPPORTED_PROTOCOL_VERSIONS) else "unknown"


def refusal_reason(headers: Headers, message: Any, body_reason: str | None) -> str:
    # In the order the SDK checks.
    if not headers.get("content-type", "").lower().startswith("application/json"):
        return "content_type_invalid"
    if body_reason is not None:
        return body_reason
    try:
        envelope = JSONRPCMessage.model_validate(message).root
    except ValidationError:
        return "envelope_invalid"
    version = version_label(headers.get("mcp-protocol-version"))
    opening = isinstance(envelope, JSONRPCRequest) and envelope.method == "initialize"
    if version not in {"absent", "supported"} and not opening:
        return "protocol_version_unsupported"
    return "unclassified"


class ProtocolRefusalGuard:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return
        first = await receive()
        message, body_reason = read_body(first.get("body", b""))
        body_reason = body_reason or envelope_reason(message)
        if first["type"] == "http.request" and body_reason in _REFUSED_BODIES:
            first = {**first, "body": _REFUSED_BODIES[body_reason]}
        pending = [first]

        async def replay() -> Message:
            return pending.pop() if pending else await receive()

        async def report(event: Message) -> None:
            if event["type"] == "http.response.start" and event["status"] == 400:
                headers = Headers(scope=scope)
                reason = refusal_reason(headers, message, body_reason)
                method = method_label(message)
                version = version_label(headers.get("mcp-protocol-version"))
                discovery = (method == "server/discover" and version == "newer"
                             and reason == "protocol_version_unsupported")
                logger.log(
                    logging.INFO if discovery else logging.WARNING,
                    "%s status=400 reason=%s method=%s protocol_version=%s",
                    "mcp_version_probe" if discovery else "mcp_protocol_refused", reason, method, version,
                )
            await send(event)

        await self.app(scope, replay, report)


def guarded_transport_app(server: FastMCP) -> Starlette:
    app = server.streamable_http_app()
    manager = server.session_manager
    # Behind the bearer check; the outer size limit hands the guard one complete, bounded body.
    limiter = manager.asgi_app
    if not isinstance(limiter, RequestBodyLimitMiddleware):
        raise RuntimeError("MCP transport must enforce the request body limit before inspection")
    limiter.app = ProtocolRefusalGuard(limiter.app)
    return app
