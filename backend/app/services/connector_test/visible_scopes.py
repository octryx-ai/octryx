"""What a connection's account can actually see: the parts every "list visible scopes" probe shares."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

import httpx

from ..connector_auth.oidc_client_credentials import OidcTokenError

PAGE_SIZE = 100
MAX_PAGES = 5
MAX_VISIBLE = PAGE_SIZE * MAX_PAGES
MAX_DIRECT = 20
TIMEOUT_SECONDS = 15
CODE_UNAVAILABLE = "visible_scopes_unavailable"


@dataclass(frozen=True, slots=True)
class VisibleScopes:
    keys: tuple[str, ...] = ()
    complete: bool = True
    # Configured keys checked one by one (beyond a cut listing): key -> visible.
    direct: dict[str, bool] = field(default_factory=dict)
    error: str | None = None
    http_status: int | None = None


class ScopeProbeError(Exception):
    def __init__(self, code: str, http_status: int | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status


def matching_keys(values: Iterable[Any], pattern: re.Pattern[str]) -> list[str]:
    return [value.strip() for value in values if isinstance(value, str) and pattern.fullmatch(value.strip())]


async def probe_get(client: Any, url: str, headers: dict[str, str], params: dict[str, Any] | None = None) -> Any:
    try:
        response = await client.get(url, headers=headers, params=params)
    except OidcTokenError as error:
        raise ScopeProbeError(error.code) from None
    return response


async def check_directly(
    client: Any, url_of: Callable[[str], str], headers: dict[str, str], keys: Iterable[str]
) -> dict[str, bool]:
    found: dict[str, bool] = {}
    for key in list(keys)[:MAX_DIRECT]:
        response = await probe_get(client, url_of(key), headers)
        if response.status_code in (401, 403, 404):
            found[key] = False
        elif response.status_code >= 400:
            raise ScopeProbeError(CODE_UNAVAILABLE, response.status_code)
        else:
            found[key] = True
    return found


def missing_from(listed: Iterable[str], configured: frozenset[str] | None) -> list[str]:
    seen = {key.upper() for key in listed}
    return sorted(key for key in configured or () if key.upper() not in seen)


async def run_scope_probe(probe: Callable[[], Awaitable[VisibleScopes]]) -> VisibleScopes:
    try:
        return await probe()
    except ScopeProbeError as failed:
        return VisibleScopes(complete=False, error=failed.code, http_status=failed.http_status)
    except (httpx.HTTPError, ValueError):
        # Transport errors (timeout, refused, TLS) and an answer that is not JSON: unavailable, no detail kept.
        return VisibleScopes(complete=False, error=CODE_UNAVAILABLE)


__all__ = [
    "CODE_UNAVAILABLE",
    "MAX_DIRECT",
    "MAX_PAGES",
    "MAX_VISIBLE",
    "PAGE_SIZE",
    "TIMEOUT_SECONDS",
    "ScopeProbeError",
    "VisibleScopes",
    "check_directly",
    "matching_keys",
    "missing_from",
    "probe_get",
    "run_scope_probe",
]
