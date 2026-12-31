"""Authenticated, egress-bound HTTP access to a Workspace's tracker connection, without a Work intake or adapter."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.connector_registry import providers

from ...connector_auth.oidc_client_credentials import OidcTokenError
from ...outbound_egress import connection_rule, egress_transport

_TIMEOUT = 30


class ConnectionTokenError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class ConnectionAccess:
    connection: str
    base_url: str
    config: Mapping[str, Any] = field(repr=False)
    headers: dict[str, str] = field(repr=False)
    http_auth: httpx.Auth | None = field(repr=False)

    def _transport(self) -> httpx.AsyncBaseTransport:
        connection = self.connection
        spec = providers().get(connection)
        if spec is None or spec.key != connection or not spec.poll:
            raise ValueError("Unsupported tracker connection")
        connection_rule(connection)
        return egress_transport(connection)

    @asynccontextmanager
    async def client(self, **options: Any) -> AsyncIterator[httpx.AsyncClient]:
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT, auth=self.http_auth,
                                         transport=self._transport(), **options) as client:
                yield client
        except OidcTokenError as error:
            raise ConnectionTokenError(error.code) from None


def connection_base_url(config: Mapping[str, Any], key: str) -> str:
    return str(config.get(key) or "").strip().rstrip("/")


__all__ = ["ConnectionAccess", "ConnectionTokenError", "connection_base_url"]
