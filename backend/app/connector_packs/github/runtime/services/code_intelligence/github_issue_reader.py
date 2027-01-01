"""Read authorized GitHub issues within one time limit, and stop where GitHub refuses the token or limits the calls."""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.services.code_intelligence.github_issue_cache import IssueCache, Scope, Target
from app.services.github_url import PUBLIC_GITHUB_API_URL, PUBLIC_GITHUB_WEB_URL
from app.services.outbound_egress import CONNECTION_GITHUB, egress_transport

logger = logging.getLogger(__name__)

MAX_RESPONSE_BYTES = 1_000_000
REQUEST_SECONDS = 3.0
TOTAL_SECONDS = 6.0
PAUSE_SECONDS = 60.0
MAX_PAUSE_SECONDS = 900.0


@dataclass(frozen=True, slots=True)
class IssueRead:
    target: Target
    scope: Scope
    token: str = field(repr=False)


class _GitHubUnavailableError(Exception):
    def __init__(self, pause_seconds: float) -> None:
        super().__init__("GitHub is limiting or failing")
        self.pause_seconds = pause_seconds


class _TokenRejectedError(Exception):
    pass


# Returns the evidence found, and whether every issue was answered.
async def read_issues(reads: list[IssueRead], cache: IssueCache) -> tuple[dict[Target, dict[str, str]], bool]:
    found: dict[Target, dict[str, str]] = {}
    try:
        async with asyncio.timeout(TOTAL_SECONDS):
            # A moved repository or issue answers with a redirect, which is not followed: the new place is not approved.
            async with httpx.AsyncClient(
                timeout=REQUEST_SECONDS, follow_redirects=False, transport=egress_transport(CONNECTION_GITHUB)
            ) as client:
                return found, await _read_each(client, reads, cache, found)
    except (TimeoutError, httpx.HTTPError, ValueError) as error:
        _log_incomplete(error)
        return found, False


async def _read_each(
    client: httpx.AsyncClient, reads: list[IssueRead], cache: IssueCache, found: dict[Target, dict[str, str]]
) -> bool:
    complete = True
    for read in reads:
        if cache.is_paused(read.scope):  # Its token was rejected earlier in this loop.
            complete = False
            continue
        try:
            issue = await _issue(client, read.target, read.token)
        except _TokenRejectedError as error:
            cache.pause(read.scope, PAUSE_SECONDS)
            _log_incomplete(error)
            complete = False
            continue
        except (httpx.HTTPError, ValueError, _GitHubUnavailableError) as error:
            cache.pause(read.scope, getattr(error, "pause_seconds", PAUSE_SECONDS))
            _log_incomplete(error)
            return False
        evidence = _evidence(read.target, issue)
        cache.remember(read.scope, read.target, evidence)
        if evidence:
            found[read.target] = evidence
    return complete


def _log_incomplete(error: Exception) -> None:
    # Only the type: the message may hold an address or a header.
    logger.warning("GitHub evidence is incomplete: %s", type(error).__name__)


async def _issue(client: httpx.AsyncClient, target: Target, token: str) -> Any:
    owner, name, number = target
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    url = f"{PUBLIC_GITHUB_API_URL}/repos/{owner}/{name}/issues/{number}"
    async with client.stream("GET", url, headers=headers) as response:
        if response.status_code == 401:
            raise _TokenRejectedError
        if _is_unavailable(response):
            raise _GitHubUnavailableError(_pause_seconds(response))
        if response.status_code != 200:
            return None
        body = bytearray()
        async for chunk in response.aiter_bytes():
            body += chunk
            if len(body) > MAX_RESPONSE_BYTES:
                return None
    try:
        return json.loads(bytes(body))
    except (ValueError, RecursionError):
        return None


# GitHub signals its rate limits with 403 as well as with 429; any other 403 is about this one issue.
def _is_unavailable(response: httpx.Response) -> bool:
    if response.status_code == 403:
        return "retry-after" in response.headers or response.headers.get("x-ratelimit-remaining", "").strip() == "0"
    return response.status_code == 429 or response.status_code >= 500


def _pause_seconds(response: httpx.Response) -> float:
    asked = response.headers.get("retry-after", "").strip()
    if not (asked.isascii() and asked.isdigit() and len(asked) < 10):
        return PAUSE_SECONDS
    return min(max(float(asked), PAUSE_SECONDS), MAX_PAUSE_SECONDS)


# Only exactly the issue asked for counts, and never a pull request.
def _evidence(target: Target, issue: Any) -> dict[str, str] | None:
    owner, name, number = target
    path = f"{owner}/{name}/issues/{number}"
    if not isinstance(issue, dict) or "pull_request" in issue:
        return None
    if type(issue.get("number")) is not int or issue["number"] != number:
        return None
    # GitHub answers with its own spelling of the owner and the name.
    if str(issue.get("html_url")).lower() != f"{PUBLIC_GITHUB_WEB_URL}/{path}".lower():
        return None
    if str(issue.get("url")).lower() != f"{PUBLIC_GITHUB_API_URL}/repos/{path}".lower():
        return None
    title, description = issue.get("title"), issue.get("body")
    if not isinstance(title, str) or not title.strip():
        return None
    return {
        "title": title,
        "description": description if isinstance(description, str) else "",
        "url": f"{PUBLIC_GITHUB_WEB_URL}/{path}",
    }


__all__ = ["IssueRead", "read_issues"]
