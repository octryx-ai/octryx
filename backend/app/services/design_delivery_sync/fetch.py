"""Routing helpers for design delivery source fetching."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import CodeRepository
from ..error_facts import error_text
from .sources import FetchFn, delivery_sources

_SECRET_PATTERNS = [
    re.compile(r"(?i)(authorization:\s*bearer\s+)[^\s,;]+"),
    re.compile(r"(?i)(api[_-]?key\s*[=:]\s*)[^\s,;]+"),
    re.compile(r"(?i)(token\s*[=:]\s*)[^\s,;]+"),
    re.compile(r"(?i)(password\s*[=:]\s*)[^\s,;]+"),
    re.compile(r"(?i)(secret\s*[=:]\s*)[^\s,;]+"),
    re.compile(r"https?://[^/\s:@]+:[^@\s/]+@"),
    re.compile(r"\b(ghp|github_pat|glpat|sk)-?[A-Za-z0-9_]{8,}\b"),
]


@dataclass(slots=True)
class DeliverySourceFetchOutcome:
    provider: str
    repository_name: str
    source_kind: str
    items: list[dict[str, Any]]
    failure: dict[str, Any] | None = None

    @property
    def failed(self) -> bool:
        return self.failure is not None


async def fetch_delivery_source_items_with_status(
    db: AsyncSession,
    *,
    repo: CodeRepository,
    source_kind: str,
    limit_per_repository: int,
    allowed_providers: set[str],
    fetchers: Mapping[str, FetchFn] | None = None,
) -> DeliverySourceFetchOutcome:
    provider = str(repo.provider or "").strip().lower()
    identity = {"provider": provider, "repository_name": str(repo.name or repo.id or ""), "source_kind": source_kind}
    if provider not in allowed_providers:
        return DeliverySourceFetchOutcome(
            **identity,
            items=[],
        )
    source = delivery_sources().get(provider)
    if source is None:
        return _failed_outcome(
            **identity,
            category="provider_unavailable",
            retryable=False,
            error="The repository provider is not installed.",
        )
    try:
        repository = source.repository(str(repo.remote_url or ""))
        if not repository:
            return _failed_outcome(
                **identity,
                category="repository_config_failed",
                retryable=False,
                error=f"{source.label} repository remote URL is missing or unsupported.",
            )
        fetcher = source.fetchers.get(source_kind)
        if fetcher is not None:
            fetcher = (fetchers or {}).get(fetcher.__name__) or fetcher
            items = await fetcher(db, **repository, limit=limit_per_repository)
            return DeliverySourceFetchOutcome(
                **identity,
                items=list(items or []),
            )
    except Exception as exc:
        return _failed_outcome(
            **identity,
            category=_classify_provider_failure(exc),
            retryable=_is_retryable_provider_failure(exc),
            error=error_text("delivery_source_fetch_failed", exc),
        )
    return _failed_outcome(
        **identity,
        category="unsupported_source_kind",
        retryable=False,
        error=f"Unsupported design delivery source kind: {source_kind}",
    )


def _failed_outcome(
    *,
    provider: str,
    repository_name: str,
    source_kind: str,
    category: str,
    retryable: bool,
    error: str,
) -> DeliverySourceFetchOutcome:
    return DeliverySourceFetchOutcome(
        provider=provider,
        repository_name=repository_name,
        source_kind=source_kind,
        items=[],
        failure={
            "provider": provider,
            "repository_name": repository_name,
            "source_kind": source_kind,
            "category": category,
            "retryable": bool(retryable),
            "error": sanitize_delivery_source_error(error),
        },
    )


def _classify_provider_failure(exc: Exception) -> str:
    text = str(exc).lower()
    if any(
        marker in text
        for marker in ["401", "403", "authorization", "unauthorized", "forbidden", "invalid token", "permission"]
    ):
        return "provider_auth_failed"
    if any(marker in text for marker in ["404", "not found", "unknown repository", "repository not found"]):
        return "provider_config_failed"
    if any(marker in text for marker in ["429", "rate limit", "timeout", "temporarily", "503", "502", "500"]):
        return "provider_retryable_failure"
    return "provider_fetch_failed"


def _is_retryable_provider_failure(exc: Exception) -> bool:
    return _classify_provider_failure(exc) in {"provider_retryable_failure", "provider_fetch_failed"}


def sanitize_delivery_source_error(value: str, *, max_length: int = 500) -> str:
    sanitized = " ".join(str(value or "").replace("\n", " ").replace("\r", " ").split())
    for pattern in _SECRET_PATTERNS:
        if pattern.pattern.startswith("https?://"):
            sanitized = pattern.sub("https://[redacted]@", sanitized)
        else:
            sanitized = pattern.sub(_redacted_match, sanitized)
    if len(sanitized) > max_length:
        return f"{sanitized[: max_length - 3]}..."
    return sanitized


def _redacted_match(match: re.Match[str]) -> str:
    return f"{match.group(1)}[redacted]" if match.groups() else "[redacted]"
