from __future__ import annotations

import logging

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from ...services.observability.logging import failure_types
from ...services.request_context import (
    generate_request_id,
    reset_current_request_id,
    safe_request_id,
    set_current_request_id,
)

logger = logging.getLogger(__name__)


class RequestContextMiddleware:
    """Keep correlation active until streaming and background work have finished."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = safe_request_id(Headers(scope=scope).get("x-request-id")) or generate_request_id()
        scope.setdefault("state", {})["request_id"] = request_id
        token = set_current_request_id(request_id)

        async def correlated_send(event: Message) -> None:
            if event["type"] == "http.response.start":
                MutableHeaders(scope=event)["X-Request-ID"] = request_id
            await send(event)

        try:
            await self.app(scope, receive, correlated_send)
        except Exception as exc:
            # The server logs after context reset. Do not include raw paths, messages or request bodies here.
            logger.error("request_failed", extra={
                "correlation_id": request_id,
                "route_template": getattr(scope.get("route"), "path", None),
                "failure_types": failure_types(exc),
            })
            raise
        finally:
            reset_current_request_id(token)
