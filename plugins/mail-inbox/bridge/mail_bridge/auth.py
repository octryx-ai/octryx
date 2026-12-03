"""Who may read the mailbox: only a Workspace activation whose MCP token the admin put into the secret file."""

from __future__ import annotations

import hmac
import json
import time
from collections.abc import Callable
from typing import Any

from .config import ConfigError, load_secrets, mcp_tokens

REFRESH_SECONDS = 5.0
REFUSED = json.dumps({"error": "mcp_token_unknown"}).encode()


class TokenGate:
    # ASGI middleware: every MCP request carries `Authorization: Bearer <token>`; anything else is a 401 and no data.
    def __init__(self, app: Any, secrets_path: str, clock: Callable[[], float] = time.monotonic) -> None:
        self._app, self._path, self._clock = app, secrets_path, clock
        self._tokens: tuple[str, ...] = ()
        self._read_at: float | None = None

    def tokens(self) -> tuple[str, ...]:
        # Re-read at most every few seconds: a rotated or added token works without a restart.
        now = self._clock()
        if self._read_at is None or now - self._read_at >= REFRESH_SECONDS:
            try:
                self._tokens = mcp_tokens(load_secrets(self._path))
            except ConfigError:
                self._tokens = ()
            self._read_at = now
        return self._tokens

    def allows(self, header: str) -> bool:
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            return False
        offered = token.strip().encode()
        return any(hmac.compare_digest(offered, known.encode()) for known in self.tokens())

    async def __call__(self, scope: dict, receive: Callable, send: Callable) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        headers = {key.lower(): value for key, value in scope.get("headers") or []}
        if self.allows(headers.get(b"authorization", b"").decode("latin-1")):
            await self._app(scope, receive, send)
            return
        await send({"type": "http.response.start", "status": 401,
                    "headers": [(b"content-type", b"application/json"), (b"www-authenticate", b"Bearer"),
                                (b"content-length", str(len(REFUSED)).encode())]})
        await send({"type": "http.response.body", "body": REFUSED})


__all__ = ["TokenGate"]
