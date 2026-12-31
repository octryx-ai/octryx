"""The agent contracts: closed vocabularies, admission refusals, sampling and the public driver catalog."""

from __future__ import annotations

import asyncio
import importlib

import httpx
import pytest

from app.agent.contracts import provider_drivers
from app.agent.contracts.error_classification import classify_runtime_error, transport_error_class
from app.agent.contracts.fallback_policy import RUNTIME_FALLBACK_MODES, is_runtime_fallback_mode
from app.agent.contracts.limits import APPROX_CHARS_PER_TOKEN
from app.agent.contracts.provider_drivers import infer_provider_runtime
from app.agent.contracts.runtime_admission import (
    RUNTIME_ADMISSION_DENIAL_KEY,
    admission_refusal_of_attempts,
    build_admission_denied_attempt,
    runtime_admission_denial,
)
from app.agent.contracts.runtime_errors import (
    NON_FALLBACKABLE_RUNTIME_ERROR_CLASSES,
    RUNTIME_ERROR_ALIAS_DENIED,
    RUNTIME_ERROR_CLASSES,
    RUNTIME_ERROR_CONTRACT_VIOLATION,
    RUNTIME_ERROR_DATA_POLICY_DENIED,
    RUNTIME_ERROR_PERMANENT,
    ProviderRuntimeError,
)
from app.agent.contracts.sampling import gateway_temperature, sampling_temperature
from app.agent.providers import get_provider
from app.agent.runtime.runtime_chat import chat_with_runtime_fallback
from app.agent.runtime.runtime_fallback import RuntimeFallbackError
from app.runtime_limits import DEFAULT_APPROX_CHARS_PER_TOKEN

_DRIVER_NAMES = (
    "DRIVER_SPECS", "SUPPORTED_DRIVERS_MESSAGE", "ProviderDriverSpec", "get_driver_spec", "infer_provider_runtime",
    "list_driver_specs", "list_supported_driver_names", "provider_supports_model_sync",
)
PROVIDER_PATHS = [("app.agent.providers.provider_registry", _DRIVER_NAMES), ("app.agent.providers", _DRIVER_NAMES[1:])]


@pytest.mark.parametrize(("path", "names"), PROVIDER_PATHS)
def test_the_provider_package_serves_the_driver_catalog_of_the_contract(path, names):
    public = importlib.import_module(path)
    assert set(names) <= set(public.__all__)
    assert [name for name in names if getattr(public, name) is not getattr(provider_drivers, name)] == []


def test_the_error_taxonomy_is_closed_and_a_billed_or_content_failure_never_falls_back():
    assert RUNTIME_ERROR_CLASSES == {
        "timeout", "unreachable", "provider_init", "context_pressure", "malformed_response", "transient", "permanent",
        "alias_denied", "data_policy_denied", "content_policy_denied", "runtime_not_allowed", "contract_violation",
        "fallback_violation"}
    assert NON_FALLBACKABLE_RUNTIME_ERROR_CLASSES == {
        "content_policy_denied", "contract_violation", "fallback_violation"}


def test_an_error_class_outside_the_closed_set_is_refused():
    with pytest.raises(ValueError, match="Unknown runtime error class"):
        ProviderRuntimeError("x", error_class="made_up")
    with pytest.raises(ValueError, match="Unknown runtime error class source"):
        ProviderRuntimeError("x", error_class=RUNTIME_ERROR_PERMANENT, error_class_source="message_pattern")


def test_the_declared_class_wins_over_transport_type_and_message():
    declared = ProviderRuntimeError("429 rate limit", error_class=RUNTIME_ERROR_CONTRACT_VIOLATION)
    assert classify_runtime_error(declared).error_class == RUNTIME_ERROR_CONTRACT_VIOLATION
    assert transport_error_class(httpx.ConnectTimeout("x")) == "timeout"
    assert transport_error_class(httpx.ConnectError("x")) == "unreachable"
    assert transport_error_class(httpx.ReadError("x")) == "transient"
    assert transport_error_class(RuntimeError("connection refused")) is None
    assert classify_runtime_error(RuntimeError("x"), provider_init=True).error_class == "provider_init"


def test_the_strongest_refusal_of_only_denied_attempts_is_reported():
    runtime = {"provider_name": "gateway", "model": "alias"}
    attempts = [build_admission_denied_attempt(runtime, {"error_class": error_class}, retry_cycle_index=0)
                for error_class in (RUNTIME_ERROR_ALIAS_DENIED, RUNTIME_ERROR_DATA_POLICY_DENIED)]
    assert admission_refusal_of_attempts(attempts) == RUNTIME_ERROR_DATA_POLICY_DENIED
    assert admission_refusal_of_attempts([*attempts, {"status": "success"}]) is None
    assert runtime_admission_denial({RUNTIME_ADMISSION_DENIAL_KEY: {}}) is None


def test_a_denied_attempt_was_never_dispatched_and_copies_its_evidence():
    evidence = {"alias": "a"}
    denial = {"error_class": RUNTIME_ERROR_ALIAS_DENIED, "message": "not granted", "reason": " no_grant ",
              "evidence": evidence}
    runtime = {"provider_name": "gateway", "model": "a", "target_id": "t", RUNTIME_ADMISSION_DENIAL_KEY: denial}
    attempt = build_admission_denied_attempt(runtime, runtime_admission_denial(runtime), retry_cycle_index=2)
    assert (attempt["status"], attempt["attempt_stage"], attempt["dispatched"]) == (
        "admission_denied", "runtime_admission", False)
    assert (attempt["target_id"], attempt["error"], attempt["admission_reason"], attempt["retry_cycle_index"]) == (
        "t", "not granted", "no_grant", 2)
    evidence["alias"] = "changed"
    assert attempt["admission_evidence"] == {"alias": "a"}


def test_a_target_temperature_wins_unless_the_model_takes_none():
    assert sampling_temperature("claude-sonnet-4-5", 0.7, target_value=0.2) == 0.2
    assert sampling_temperature("claude-sonnet-4-5", None) == 0.0
    assert sampling_temperature("claude-opus-5-5", 0.7, target_value=0.2) is None
    # The gateway is not given the model: only an explicit override withholds the value.
    assert (gateway_temperature(0.7), gateway_temperature(None), gateway_temperature(0.7, target_value=0.2)) == (
        0.7, None, 0.2)
    assert gateway_temperature(0.7, override=False, target_value=0.2) is None


def test_limits_modes_and_driver_ids_are_closed():
    assert APPROX_CHARS_PER_TOKEN == DEFAULT_APPROX_CHARS_PER_TOKEN
    assert RUNTIME_FALLBACK_MODES == {"all_runtimes", "first_runtime_only"}
    assert is_runtime_fallback_mode(" First_Runtime_Only ")
    assert not is_runtime_fallback_mode("some_runtimes")
    assert infer_provider_runtime(driver="openai")["driver"] == ""
    assert infer_provider_runtime(driver=" LiteLLM_Gateway ")["driver"] == "litellm_gateway"


def test_the_chain_classifies_the_real_factorys_refusal_by_the_shared_contract():
    runtime = {"provider_name": "acceptance", "driver": "openai", "model": "m", "target_id": "t"}
    with pytest.raises(ProviderRuntimeError) as refused:
        get_provider(**{key: runtime[key] for key in ("provider_name", "driver")})
    assert refused.value.runtime_error_class == RUNTIME_ERROR_PERMANENT

    with pytest.raises(RuntimeFallbackError) as failed:
        asyncio.run(chat_with_runtime_fallback([runtime], messages=[{"role": "user", "content": "hi"}], tools=None))
    attempt = failed.value.runtime_attempts[0]
    assert (attempt["attempt_stage"], attempt["error_class"], attempt["error_class_source"]) == (
        "provider_init", RUNTIME_ERROR_PERMANENT, "explicit")
