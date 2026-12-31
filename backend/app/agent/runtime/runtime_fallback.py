"""Runtime selection and fallback chat helpers for the engine."""

import asyncio
import time
from collections.abc import Callable
from typing import Any

from app.agent.contracts.error_classification import classify_runtime_error
from app.agent.contracts.fallback_policy import RUNTIME_FALLBACK_MODE_FIRST_RUNTIME_ONLY
from app.agent.contracts.runtime_admission import runtime_admission_denial
from app.agent.contracts.runtime_errors import (
    CLASSIFICATION_SOURCE_EXCEPTION_TYPE,
    NON_FALLBACKABLE_RUNTIME_ERROR_CLASSES,
)
from app.agent.providers import get_provider as _default_get_provider
from app.agent.runtime import runtime_target as target
from app.agent.runtime.attempt_admission import (
    CHAIN_HALT_ERROR_CLASS,
    record_admission_denial,
    record_chain_halt,
)
from app.agent.runtime.attempts import _build_runtime_attempt, _record_retry_history
from app.agent.runtime.billed_answer import billed_answer
from app.agent.runtime.retry_policy import (
    RUNTIME_FALLBACK_MODE_ALL_RUNTIMES,
    RuntimeRetryPlan,
    plan_exception_retry,
    plan_timeout_retry,
)
from app.agent.runtime.runtime_recovery_telemetry import attach_runtime_recovery_telemetry
from app.agent.runtime.runtime_target import runtime_client_kwargs_for_turn as _runtime_client_kwargs_for_turn
from app.services.content_contract.notices import attach_to_attempt as attach_content_notice
from app.services.model_dispatch.turn import model_turn


class RuntimeFallbackError(RuntimeError):
    def __init__(self, message: str, attempts: list[dict[str, Any]], billed_answer: dict[str, Any] | None = None):
        super().__init__(message)
        self.runtime_attempts = attempts
        self.billed_answer = billed_answer


_RETRY, _STOP = "retry", "stop"


class _FallbackChain:
    def __init__(self, runtimes: list[dict], *, messages: list[dict], tools: list[dict] | None, max_tokens: int,
                 reasoning_effort: str | None, request_timeout_seconds: float, provider_factory,
                 retry_policy: dict[str, Any], context_guard: Callable[[dict, list[dict]], None] | None) -> None:
        self.runtimes, self.messages, self.tools, self.max_tokens = runtimes, messages, tools, max_tokens
        self.reasoning_effort, self.request_timeout_seconds = reasoning_effort, request_timeout_seconds
        self.provider_factory, self.context_guard = provider_factory or _default_get_provider, context_guard
        # Tool-enabled turns are already expensive and user-visible. Repeating the entire runtime chain after every
        # provider has already timed out or gone unreachable turns a single chat request into a multi-minute stall.
        # Keep the synchronous contract bounded to one full chain for tool-capable runs.
        self.max_cycle_retries = 0 if tools else max(0, int(retry_policy.get("max_retries") or 0))
        self.unreachable_pause = max(0.0, float(retry_policy.get("pause_seconds") or 0.0))
        fallback_mode = str(retry_policy.get("fallback_mode") or RUNTIME_FALLBACK_MODE_ALL_RUNTIMES)
        self.fallback_allowed = fallback_mode != RUNTIME_FALLBACK_MODE_FIRST_RUNTIME_ONLY
        self.attempts: list[dict[str, Any]] = []
        self.cycle = 0
        self.cycle_errors: list[str] = []
        self.billed_answer: dict[str, Any] | None = None

    async def run(self) -> tuple[dict, dict, list[dict[str, Any]]]:
        with model_turn(self.request_timeout_seconds) as self.turn:
            return await self._run_cycles()

    async def _run_cycles(self) -> tuple[dict, dict, list[dict[str, Any]]]:
        for cycle in range(self.max_cycle_retries + 1):
            self.cycle, self.cycle_errors = cycle, []
            cycle_start = len(self.attempts)
            result, halted, runtime_index = await self._run_cycle()
            if result is not None:
                return result
            if halted:
                record_chain_halt(runtime_count=len(self.runtimes), runtime_index=runtime_index,
                                  retry_cycle_index=cycle, error_class=CHAIN_HALT_ERROR_CLASS,
                                  attempts=self.attempts)
                self.attempts, _ = attach_runtime_recovery_telemetry(self.attempts)
                raise RuntimeFallbackError("All configured runtime targets failed:\n" + "\n".join(self.cycle_errors),
                                           self.attempts, self.billed_answer)
            if (cycle < self.max_cycle_retries and self.turn.permits(self.unreachable_pause)
                    and target.all_unreachable(self.attempts[cycle_start:])):
                self.attempts.append(target.retry_wait(cycle, self.unreachable_pause))
                if self.unreachable_pause > 0:
                    await asyncio.sleep(self.unreachable_pause)
                continue
            break
        self.attempts, _ = attach_runtime_recovery_telemetry(self.attempts)
        final_attempts = [attempt for attempt in self.attempts if attempt.get("status") != "retry_wait"]
        if target.all_unreachable([attempt for attempt in final_attempts if attempt.get("retry_cycle_index") == self.cycle]):
            raise RuntimeFallbackError(
                "No runtime is currently reachable. All configured runtimes were unreachable or non-responsive.",
                self.attempts,
            )
        raise RuntimeFallbackError("All configured runtime targets failed:\n" + "\n".join(self.cycle_errors), self.attempts)

    async def _run_cycle(self) -> tuple[tuple | None, bool, int]:
        # (the response, the runtime and the attempts | None, whether the chain halts, the last runtime's index)
        runtime_index = 0
        for runtime_index, runtime in enumerate(self.runtimes):
            if not target.runtime_supports_requested_tools(runtime, tools=self.tools):
                target.skip_without_tools(self.attempts, self.cycle_errors, self.cycle, runtime)
                continue
            admission_denial = runtime_admission_denial(runtime)
            if admission_denial is not None:
                record_admission_denial(runtime, admission_denial, retry_cycle_index=self.cycle,
                                        attempts=self.attempts, cycle_errors=self.cycle_errors)
                continue
            result, non_fallbackable = await self._try_runtime(runtime, runtime_index)
            if result is not None:
                return result, False, runtime_index
            if non_fallbackable:
                # A served response violated its pinned contract. Another attempt would buy a second billable
                # answer for a deterministic defect, so the chain stops here.
                return None, True, runtime_index
            if not self.fallback_allowed and runtime_index < len(self.runtimes) - 1:
                target.deny_fallback(self.attempts, self.cycle_errors, self.cycle, len(self.runtimes) - runtime_index - 1)
                break
        return None, False, runtime_index

    async def _try_runtime(self, runtime: dict, runtime_index: int) -> tuple[tuple | None, bool]:
        state = target.RuntimeTry(messages=self.messages, max_tokens=self.max_tokens,
                            transient=target.resolve_retry_count(runtime, "max_runtime_retries", default=1),
                            context=target.resolve_retry_count(runtime, "max_context_retries", default=1),
                            malformed=target.resolve_retry_count(runtime, "max_malformed_retries", default=1))
        has_additional = self.fallback_allowed and runtime_index < len(self.runtimes) - 1
        while True:
            if self.context_guard is not None:
                try:
                    self.context_guard(runtime, state.messages)
                except Exception as error:
                    error.runtime_attempts = list(self.attempts)
                    raise
            outcome = await self._call(runtime, state, has_additional)
            if outcome == _RETRY:
                continue
            if outcome == _STOP:
                return None, state.non_fallbackable
            return outcome, False

    async def _call(self, runtime: dict, state: target.RuntimeTry, has_additional: bool):
        # The response, the runtime and the attempts on success; else _RETRY or _STOP.
        previous_count = len(self.attempts)
        client = None
        started = time.perf_counter()
        timeout_seconds = min(target.timeout_seconds(runtime, self.request_timeout_seconds), self.turn.remaining())
        try:
            self.turn.begin()
        except TimeoutError:
            # The rejected request owns no attempt. Settling here would close the parent request.
            raise RuntimeFallbackError("Model turn exhausted", self.attempts) from None
        try:
            client = self.provider_factory(**target.provider_factory_kwargs(self.provider_factory,
                                                                      _runtime_client_kwargs_for_turn(runtime)))
            chat_kwargs = {
                "messages": target.messages_for_runtime(state.messages),
                "tools": self.tools,
                "model": runtime["model"],
                "max_tokens": int(runtime.get("max_tokens_per_request") or state.max_tokens),
            }
            if self.reasoning_effort is not None:
                chat_kwargs["reasoning_effort"] = self.reasoning_effort
            response = await asyncio.wait_for(client.chat(**chat_kwargs), timeout=timeout_seconds)
            self.turn.finish("served")
            return self._answered(runtime, state, response, int((time.perf_counter() - started) * 1000))
        except TimeoutError:
            self.turn.finish()
            return await self._timed_out(runtime, state, has_additional, started, timeout_seconds)
        except Exception as exc:
            self.turn.finish()
            return await self._failed(runtime, state, has_additional, started, exc, client)
        finally:
            if len(self.attempts) > previous_count:
                self.attempts[-1].update(self.turn.evidence())
            if client is not None:
                try:
                    await client.close()
                except Exception:
                    pass

    def _answered(self, runtime: dict, state: target.RuntimeTry, response: dict, duration_ms: int):
        normalized_response = dict(response or {})
        usage = dict(normalized_response.get("usage") or {}) if isinstance(normalized_response.get("usage"), dict) \
            else {}
        usage.setdefault("request_duration_ms", duration_ms)
        normalized_response["usage"] = usage
        normalized_response["model"] = str(normalized_response.get("model") or runtime.get("model") or "").strip()
        content = str(response.get("content") or "")
        if not content.strip() and not (response.get("tool_calls") or []):
            if len(self.runtimes) == 1 and not str(runtime.get("target_id") or "").strip():
                normalized_response["empty_assistant_output"] = True
                self.attempts.append(_build_runtime_attempt(
                    runtime, status="success", duration_ms=duration_ms, retry_index=state.index,
                    retry_history=state.history, empty_assistant_output=True, retry_cycle_index=self.cycle))
                self.attempts, _ = attach_runtime_recovery_telemetry(self.attempts)
                return normalized_response, runtime, self.attempts
            error_message = "empty assistant output without tool calls"
            self.billed_answer = billed_answer(runtime, normalized_response, self.turn.attempt_id)
            # Another target would buy a second answer for a request that was, or may have been, charged.
            state.non_fallbackable = self.turn.possible_charge or self.billed_answer is not None
            self.attempts.append(_build_runtime_attempt(
                runtime, status="error", duration_ms=duration_ms, error=error_message, error_class="empty_output",
                attempt_stage="chat", retry_decision="final_error" if state.non_fallbackable else "fallback_next_runtime",
                retry_index=state.index, empty_assistant_output=True, retry_cycle_index=self.cycle))
            self.cycle_errors.append(f"{target.label(runtime)}: {error_message}")
            return _STOP
        self.attempts.append(_build_runtime_attempt(
            runtime, status="success", duration_ms=duration_ms, retry_index=state.index,
            retry_history=state.history, retry_cycle_index=self.cycle))
        attach_content_notice(self.attempts[-1], response)  # what a content policy changed
        self.attempts, _ = attach_runtime_recovery_telemetry(self.attempts)
        return normalized_response, runtime, self.attempts

    async def _timed_out(self, runtime: dict, state: target.RuntimeTry, has_additional: bool, started: float,
                         timeout_seconds: float) -> str:
        error_message = f"request timed out after {timeout_seconds:.0f}s"
        retry_plan = plan_timeout_retry(has_additional_runtimes=has_additional,
                                        transient_retries_remaining=state.transient, retry_index=state.index)
        if not self.turn.permits(retry_plan.sleep_seconds):
            state.non_fallbackable = True
            retry_plan = RuntimeRetryPlan(retry_decision="final_error")
        self.attempts.append(_build_runtime_attempt(
            runtime, status="error", duration_ms=int((time.perf_counter() - started) * 1000), error=error_message,
            error_class="timeout",
            # Caught by exception type (``TimeoutError``), never by message.
            error_class_source=CLASSIFICATION_SOURCE_EXCEPTION_TYPE, attempt_stage="chat",
            retry_decision=retry_plan.retry_decision, retry_index=state.index, retry_cycle_index=self.cycle))
        self.cycle_errors.append(f"{target.label(runtime)}: {error_message}")
        if not retry_plan.should_retry:
            return _STOP
        state.transient -= 1
        _record_retry_history(state.history, retry_index=state.index + 1, error_class="timeout",
                              retry_decision=retry_plan.retry_decision, error=error_message)
        state.index += 1
        await asyncio.sleep(retry_plan.sleep_seconds)
        return _RETRY

    async def _failed(self, runtime: dict, state: target.RuntimeTry, has_additional: bool, started: float,
                      exc: Exception, client) -> str:
        error_message = str(exc)
        classification = classify_runtime_error(exc, provider_init=client is None)
        error_class = classification.error_class
        state.non_fallbackable = error_class in NON_FALLBACKABLE_RUNTIME_ERROR_CLASSES
        retry_plan = plan_exception_retry(
            error_class=error_class, has_additional_runtimes=has_additional,
            transient_retries_remaining=state.transient, context_retries_remaining=state.context,
            malformed_retries_remaining=state.malformed, attempt_messages=state.messages,
            attempt_max_tokens=state.max_tokens, default_max_tokens=self.max_tokens, retry_index=state.index,
            context_pressure_retry_messages=target.context_pressure_retry_messages)
        if not self.turn.permits(retry_plan.sleep_seconds):
            state.non_fallbackable = True
            retry_plan = RuntimeRetryPlan(retry_decision="final_error")
        self.attempts.append(_build_runtime_attempt(
            runtime, status="error", duration_ms=int((time.perf_counter() - started) * 1000), error=error_message,
            error_class=error_class, error_class_source=classification.source,
            attempt_stage="provider_init" if client is None else "chat", retry_decision=retry_plan.retry_decision,
            retry_index=state.index, retry_cycle_index=self.cycle))
        # A provider's own sanitized cause (``ProviderRuntimeError.safe_detail``), never ``str(exc)``.
        if isinstance(getattr(exc, "safe_detail", None), str) and exc.safe_detail:
            self.attempts[-1]["safe_detail"] = exc.safe_detail[:400]
        attach_content_notice(self.attempts[-1], exc)  # a content refusal's chat notice
        self.cycle_errors.append(f"{target.label(runtime)}: {error_message}")
        if not retry_plan.should_retry:
            return _STOP
        if error_class == "context_pressure":
            state.context -= 1
            state.messages = retry_plan.next_messages or state.messages
            state.max_tokens = retry_plan.next_max_tokens or state.max_tokens
        elif error_class == "malformed_response":
            state.malformed -= 1
        elif error_class in {"transient", "timeout"}:
            state.transient -= 1
        _record_retry_history(state.history, retry_index=state.index + 1, error_class=error_class,
                              retry_decision=retry_plan.retry_decision, error=error_message)
        state.index += 1
        if retry_plan.sleep_seconds > 0:
            await asyncio.sleep(retry_plan.sleep_seconds)
        return _RETRY
