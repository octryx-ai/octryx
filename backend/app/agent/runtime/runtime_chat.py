"""One model request over a caller's admitted runtimes, for callers outside the runtime package."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .retry_policy import RuntimeRetryPolicy
from .runtime_fallback import _FallbackChain


async def chat_with_runtime_fallback(
    runtimes: list[dict],
    *,
    messages: list[dict],
    tools: list[dict] | None,
    max_tokens: int = 4096,
    reasoning_effort: str | None = None,
    request_timeout_seconds: float = 150.0,
    get_provider_func: Callable[..., Any] | None = None,
    retry_policy: RuntimeRetryPolicy | None = None,
) -> tuple[dict, dict, list[dict[str, Any]]]:
    # Without a retry policy: one pass over all runtimes. Context guards stay the chain's own.
    # The caller sets the ``model_call_scope``; a ``RuntimeFallbackError`` carries the failed request's attempts.
    return await _FallbackChain(runtimes, messages=messages, tools=tools, max_tokens=max_tokens,
                                reasoning_effort=reasoning_effort, request_timeout_seconds=request_timeout_seconds,
                                provider_factory=get_provider_func, retry_policy=dict(retry_policy or {}),
                                context_guard=None).run()


__all__ = ["chat_with_runtime_fallback"]
