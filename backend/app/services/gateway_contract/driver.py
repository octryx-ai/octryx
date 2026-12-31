"""The provider driver key of the governed LiteLLM gateway and the check that a runtime target uses it."""

from __future__ import annotations

from typing import Any

LITELLM_GATEWAY_DRIVER = "litellm_gateway"


def runtime_uses_gateway_driver(runtime: Any) -> bool:
    if not isinstance(runtime, dict):
        return False
    driver = str(runtime.get("driver") or runtime.get("provider_name") or "").strip().lower()
    return driver == LITELLM_GATEWAY_DRIVER


__all__ = ["LITELLM_GATEWAY_DRIVER", "runtime_uses_gateway_driver"]
