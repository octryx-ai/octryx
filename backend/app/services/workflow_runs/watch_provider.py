"""Event readers for workflow watches supplied by installed providers."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.connector_registry import provider_modules

from ..pull_request_events import WebhookReader
from .platform.availability import installed


def _every_event_decides(_event: Any, _target: dict[str, Any]) -> bool:
    return True


def _never_approved(_result: dict[str, Any]) -> bool:
    return False


@dataclass(frozen=True, slots=True)
class WatchProvider:
    scm: WebhookReader | None = None
    ci: WebhookReader | None = None
    #: Whether one CI event of the watched commit settles the watch; otherwise the poll judges the whole commit.
    ci_decides: Callable[[Any, dict[str, Any]], bool] = _every_event_decides
    #: Whether a polled pull request says that it is approved.
    approved: Callable[[dict[str, Any]], bool] = _never_approved
    #: The waiting reason shown while its CI cannot be read; empty where the read never reports that.
    ci_access_reason: str = ""


def watch_providers() -> dict[str, WatchProvider]:
    modules = provider_modules("workflow_watch", point="workflow.watch")
    return {key: module.WATCH for key, module in modules.items() if installed(key)}


def ci_access_reasons() -> frozenset[str]:
    return frozenset(provider.ci_access_reason for provider in watch_providers().values() if provider.ci_access_reason)


__all__ = ["WatchProvider", "ci_access_reasons", "watch_providers"]
