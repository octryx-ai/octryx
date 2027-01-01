"""Field rules of one provider model edit: flags, the output budget and the answer to a new model."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from ....models import LLMModel


def _apply_model_flags(model: LLMModel, payload: dict[str, Any]) -> None:
    if payload.get("is_active") is not None:
        model.is_active = bool(payload["is_active"])
    if payload.get("display_name") is not None:
        model.display_name = str(payload["display_name"])
    if payload.get("supports_tools") is not None:
        model.supports_tools = bool(payload["supports_tools"])
    if payload.get("supports_vision") is not None:
        model.supports_vision = bool(payload["supports_vision"])


def _apply_model_output_budget(model: LLMModel, payload: dict[str, Any]) -> None:
    if "max_tokens_per_request" in payload:
        raw_output_budget = payload.get("max_tokens_per_request")
        if raw_output_budget in ("", 0, "0", None):
            model.max_tokens_per_request = None
        else:
            budget = int(raw_output_budget)
            if budget < 256:
                raise HTTPException(status_code=400, detail="max_tokens_per_request must be at least 256")
            model.max_tokens_per_request = budget


def _new_model_max_tokens_per_request(payload: dict[str, Any]) -> int | None:
    max_tokens_per_request = None
    raw_output_budget = payload.get("max_tokens_per_request")
    if raw_output_budget not in ("", 0, "0", None):
        max_tokens_per_request = int(raw_output_budget)
        if max_tokens_per_request < 256:
            raise HTTPException(status_code=400, detail="max_tokens_per_request must be at least 256")
    return max_tokens_per_request


def _added_model_payload(model: LLMModel) -> dict[str, Any]:
    return {
        "id": model.id,
        "model_id": model.model_id,
        "display_name": model.display_name,
        "is_active": True,
        "supports_tools": model.supports_tools,
        "supports_vision": model.supports_vision,
        "context_length": model.context_length,
        "max_tokens_per_request": model.max_tokens_per_request,
        "pricing_input": model.pricing_input,
        "pricing_output": model.pricing_output,
    }
