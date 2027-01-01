"""The HTTP leg of a custom REST call: pinned egress, redirects of a read on the same host only, bounded retries."""

from __future__ import annotations

import asyncio
import email.utils
import time
from typing import Any

import httpx

from ..outbound_egress import CONNECTION_CUSTOM_REST, EgressRefusedError, confirms_write, egress_transport

MAX_REDIRECTS = 5
MAX_RETRIES = 2
RETRY_STATUSES = frozenset({429, 503})
_SAFE_METHODS = frozenset({"GET", "HEAD"})
_REFUSED = 429
_BODY_HEADERS = frozenset({"content-length", "content-type", "content-encoding", "transfer-encoding"})


class RedirectRefusedError(httpx.HTTPError):
    pass


class WriteUnconfirmedError(httpx.HTTPError):
    pass


def rest_client(timeout: float) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=timeout, follow_redirects=False, trust_env=False, transport=egress_transport(CONNECTION_CUSTOM_REST)
    )


async def _sleep(seconds: float) -> None:
    await asyncio.sleep(seconds)


def retry_after_seconds(response: httpx.Response, *, cap: float) -> float:
    raw = str(response.headers.get("retry-after") or "").strip()
    seconds = 1.0
    if raw.isdigit():
        seconds = float(raw)
    elif raw:
        parsed = email.utils.parsedate_to_datetime(raw) if raw else None
        if parsed is not None:
            seconds = max(0.0, parsed.timestamp() - time.time())
    return max(0.0, min(seconds, cap))


def _same_origin(first: httpx.URL, second: httpx.URL) -> bool:
    return first.host == second.host and first.port == second.port and first.scheme == second.scheme


def _redirected(client: httpx.AsyncClient, request: httpx.Request, response: httpx.Response, *,
                origin: httpx.URL) -> httpx.Request:
    location = response.headers.get("location") or ""
    if not location:
        raise RedirectRefusedError("redirect_without_location")
    target = request.url.join(location)
    if not _same_origin(origin, target):
        raise RedirectRefusedError("redirect_to_other_host")
    if response.status_code == 303:
        headers = [(name, value) for name, value in request.headers.multi_items() if name not in _BODY_HEADERS]
        return client.build_request("GET", target, headers=headers)
    content = None if request.method == "GET" else request.content
    return client.build_request(request.method, target, headers=request.headers, content=content)


async def _send_following(client: httpx.AsyncClient, request: httpx.Request) -> httpx.Response:
    origin = request.url
    for _ in range(MAX_REDIRECTS + 1):
        response = await client.send(request)
        if not response.is_redirect:
            return response
        await response.aclose()
        request = _redirected(client, request, response, origin=origin)
    raise RedirectRefusedError("too_many_redirects")


def _unconfirmed(response: httpx.Response, earlier: list[int]) -> bool:
    # A refusal of the last request says nothing about an earlier one the target may have carried out.
    refused = 400 <= response.status_code < 500
    return not confirms_write(response) or (refused and any(status != _REFUSED for status in earlier))


async def send(client: httpx.AsyncClient, request: httpx.Request, *, timeout: float, retryable: bool | None = None,
               writes: bool | None = None) -> tuple[httpx.Response, int]:
    safe = request.method in _SAFE_METHODS
    may_retry = safe if retryable is None else retryable
    is_write = not safe if writes is None else writes
    earlier: list[int] = []
    while True:
        try:
            response = await (client.send(request) if is_write else _send_following(client, request))
        except EgressRefusedError:
            if is_write and any(status != _REFUSED for status in earlier):
                raise WriteUnconfirmedError("write_unconfirmed") from None
            raise
        if may_retry and response.status_code in RETRY_STATUSES and len(earlier) < MAX_RETRIES:
            earlier.append(response.status_code)
            await _sleep(retry_after_seconds(response, cap=timeout))
            continue
        if is_write and _unconfirmed(response, earlier):
            await response.aclose()
            raise WriteUnconfirmedError("write_unconfirmed")
        return response, len(earlier)


def response_json(response: httpx.Response) -> Any:
    if not response.content:
        return None
    try:
        return response.json()
    except ValueError:
        return response.text


__all__ = ["MAX_RETRIES", "RedirectRefusedError", "WriteUnconfirmedError", "response_json", "rest_client",
           "retry_after_seconds", "send"]
