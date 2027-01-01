"""Per-target state and request preparation for the runtime chain."""

import inspect
import math
from dataclasses import dataclass, field
from typing import Any

from app.agent.runtime.message_helpers import _estimate_message_tokens, _trim_messages_to_budget

_NON_CLIENT_KEYS = frozenset({
    "provider_id",
    "target_id",
    "priority",
    "model",
    "supports_tools",
    "supports_vision",
    "max_tokens_per_request",
    "request_timeout_seconds",
})


def runtime_client_kwargs_for_turn(runtime: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in runtime.items() if key not in _NON_CLIENT_KEYS}


def runtime_supports_requested_tools(runtime: dict[str, Any], *, tools: list[dict] | None) -> bool:
    return not tools or runtime.get("supports_tools") is not False


def provider_factory_kwargs(provider_factory, client_kwargs: dict[str, Any]) -> dict[str, Any]:
    try:
        signature = inspect.signature(provider_factory)
    except (TypeError, ValueError):
        return client_kwargs
    parameters = list(signature.parameters.values())
    if any(param.kind == inspect.Parameter.VAR_KEYWORD for param in parameters):
        return client_kwargs
    allowed_names = {
        param.name
        for param in parameters
        if param.kind in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)
    }
    return {key: value for key, value in client_kwargs.items() if key in allowed_names}


def resolve_retry_count(runtime: dict[str, Any], key: str, *, default: int = 1) -> int:
    raw_value = runtime.get(key)
    if raw_value is None:
        return max(0, int(default))
    try:
        return max(0, int(raw_value))
    except (TypeError, ValueError):
        return max(0, int(default))


def context_pressure_retry_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    estimated = _estimate_message_tokens(messages)
    if estimated <= 1:
        return messages
    target_budget = max(512, math.floor(estimated * 0.7))
    trimmed = _trim_messages_to_budget(messages, target_budget)
    return trimmed if trimmed != messages else _trim_messages_to_budget(messages, max(256, estimated - 512))


def messages_for_runtime(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{key: value for key, value in message.items() if key != "cache_scope"} for message in messages]


def _unreachable(attempt: dict[str, Any]) -> bool:
    return attempt.get("status") == "error" and attempt.get("error_class") == "unreachable"


def all_unreachable(cycle_attempts: list[dict[str, Any]]) -> bool:
    return bool(cycle_attempts) and all(_unreachable(attempt) for attempt in cycle_attempts)


def label(runtime: dict) -> str:
    return f"{runtime['provider_name']}:{runtime['model']}"


@dataclass
class RuntimeTry:
    # One runtime's attempts within a cycle: what it sends next and the retries it has left.
    messages: list[dict]
    max_tokens: int
    transient: int
    context: int
    malformed: int
    index: int = 0
    history: list[dict[str, Any]] = field(default_factory=list)
    non_fallbackable: bool = False


def skip_without_tools(attempts, errors, cycle, runtime: dict) -> None:
    attempts.append({
        "provider": runtime.get("provider_name"),
        "model": runtime.get("model"),
        "target_id": runtime.get("target_id"),
        "priority": runtime.get("priority"),
        "status": "skipped",
        "error": "runtime does not support requested tool calls",
        "retry_cycle_index": cycle,
    })
    errors.append(f"{label(runtime)}: runtime does not support requested tool calls")

def deny_fallback(attempts, errors, cycle, skipped_runtime_count: int) -> None:
    attempts.append({
        "provider": "runtime-fallback",
        "model": "fallback-policy",
        "status": "fallback_denied",
        "retry_cycle_index": cycle,
        "retry_decision": "final_error",
        "error_class": "fallback_denied_by_policy",
        "error": (
            "Runtime fallback policy 'first_runtime_only' stopped this turn after the "
            f"first runtime failed; {skipped_runtime_count} configured fallback runtime(s) were not tried."
        ),
    })
    errors.append("runtime fallback to additional runtimes denied by policy (first_runtime_only)")

def timeout_seconds(runtime: dict, default: float) -> float:
    try:
        seconds = float(runtime.get("request_timeout_seconds"))
    except (TypeError, ValueError):
        seconds = float(default)
    return seconds if seconds > 0 else float(default)


def retry_wait(cycle: int, seconds: float) -> dict[str, Any]:
    return {
        "provider": "runtime-fallback",
        "model": "retry-loop",
        "status": "retry_wait",
        "retry_cycle_index": cycle,
        "retry_decision": "retry_all_runtimes",
        "sleep_seconds": seconds,
        "error_class": "all_runtimes_unreachable",
        "error": "all configured runtimes were unreachable or non-responsive in this retry cycle",
    }
