"""What the connections of source-control connectors share: repository keys, allowlists and token guards."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .descriptor import UnitIncompleteError

SEGMENT = r"[A-Za-z0-9_.~-]+"
SHARED_CI_TOOLS = frozenset({
    "get_job_logs", "get_pipeline_logs", "trigger_workflow", "retry_job", "cancel_pipeline", "list_artifacts",
    "get_artifact", "get_test_results",
})


def text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def resolved(config: dict, name: str) -> bool:
    return bool(text(config.get(name)))


def unavailable(message: str) -> UnitIncompleteError:
    return UnitIncompleteError("named_connection_credential_unavailable", message)


def repositories_only(rules: list[Any], keys: frozenset[str]) -> list[Any]:
    return [] if any("/" not in key for key in keys) else rules


def token_guard(url_field: str | None, token_field: str) -> Callable[[dict], None]:
    def guard(config: dict) -> None:
        if (url_field and not resolved(config, url_field)) or not resolved(config, token_field):
            raise unavailable("its URL or token is not available (no anonymous call).")

    return guard


__all__ = ["SEGMENT", "SHARED_CI_TOOLS", "repositories_only", "resolved", "text", "token_guard", "unavailable"]
