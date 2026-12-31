"""Accounting facts of an answer the runtime chain refuses although the provider reported its usage."""

from __future__ import annotations

from typing import Any

from app.services.model_cost.contract import COST_SOURCES, USAGE_COST_SOURCE_KEY, parse_reported_cost


def _reported_usage(usage: dict[str, Any]) -> dict[str, Any] | None:
    facts = {key: usage[key] for key in ("prompt_tokens", "completion_tokens", "cost")
             if isinstance(usage.get(key), (int, float)) and parse_reported_cost(usage[key]) is not None}
    if not facts.get("prompt_tokens"):
        return None  # the gateway's usage contract: no answer is billed without prompt tokens
    if usage.get(USAGE_COST_SOURCE_KEY) is not None:
        source = str(usage[USAGE_COST_SOURCE_KEY])
        facts[USAGE_COST_SOURCE_KEY] = source if source in COST_SOURCES else ""  # accounted as an unknown source
    return facts


# These facts travel on an exception, so they never include the answer's content or the runtime's credentials.
def billed_answer(runtime: dict[str, Any], response: dict[str, Any], attempt_id: str) -> dict[str, Any] | None:
    usage = _reported_usage(response["usage"])
    if usage is None:
        return None
    return {"attempt_id": attempt_id, "provider_name": runtime.get("provider_name"), "driver": runtime.get("driver"),
            "model": response["model"], "usage": usage}


__all__ = ["billed_answer"]
