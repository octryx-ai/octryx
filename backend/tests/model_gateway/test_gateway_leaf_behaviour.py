"""What the lower gateway contracts decide on their own: cost, refusal, error, policy section and alias record."""

from __future__ import annotations

import httpx
import pytest

from app.agent.contracts.runtime_errors import (
    RUNTIME_ERROR_TIMEOUT,
    RUNTIME_ERROR_UNREACHABLE,
    ProviderRuntimeError,
)
from app.services.data_policy_contract import declared_classification
from app.services.gateway_contract.alias_entry import AliasCostContract, gateway_config_section
from app.services.gateway_contract.driver import runtime_uses_gateway_driver
from app.services.gateway_contract.errors import (
    GATEWAY_STATE_ALIAS_DENIED,
    GATEWAY_STATE_CONTENT_POLICY_DENIED,
    GATEWAY_STATE_DATA_POLICY_DENIED,
    GATEWAY_STATE_VIRTUAL_KEY_MISSING,
    LiteLLMGatewayError,
    gateway_transport_error,
)
from app.services.gateway_contract.refusals import (
    MODEL_NOT_ADMITTED_HINT,
    REASON_BUDGET_EXCEEDED,
    STATE_DENIED,
    STATE_NEEDS_CONFIGURATION,
    STATE_UNAUTHORIZED,
    refusal,
)
from app.services.model_cost.contract import COST_SOURCE_CATALOG_PRICING, COST_SOURCE_GOVERNED_FREE
from app.services.model_dispatch.owners import dispatch_owner
from app.services.model_gateway.inbound.refusals import refusal_for_admission_error


@pytest.mark.parametrize(("state", "status", "error_type"), [
    (STATE_DENIED, 403, "permission_error"),
    (STATE_NEEDS_CONFIGURATION, 400, "invalid_request_error"),
    (STATE_UNAUTHORIZED, 401, "authentication_error"),
])
def test_a_refusal_state_fixes_status_and_error_type(state, status, error_type):
    item = refusal(state, "some_reason")
    assert (item.http_status, item.error_type) == (status, error_type)


def test_a_refusal_message_names_state_reason_and_the_reasons_hint():
    message = refusal(STATE_DENIED, REASON_BUDGET_EXCEEDED).message()
    assert message.startswith("Octryx gateway: denied (budget_exceeded). ")
    assert "budget policy blocks" in message


@pytest.mark.parametrize(("gateway_state", "state"), [
    (GATEWAY_STATE_ALIAS_DENIED, STATE_DENIED),
    (GATEWAY_STATE_DATA_POLICY_DENIED, STATE_DENIED),
    (GATEWAY_STATE_CONTENT_POLICY_DENIED, STATE_DENIED),
    (GATEWAY_STATE_VIRTUAL_KEY_MISSING, STATE_NEEDS_CONFIGURATION),
])
def test_an_admission_error_becomes_a_policy_or_a_configuration_refusal(gateway_state, state):
    item = refusal_for_admission_error(LiteLLMGatewayError(gateway_state, denial_reason="why"))
    assert (item.state, item.reason) == (state, "why")
    assert (item.hint == MODEL_NOT_ADMITTED_HINT) is (gateway_state == GATEWAY_STATE_ALIAS_DENIED)


def test_a_gateway_error_is_a_provider_error_and_drops_a_reason_that_is_no_code():
    error = LiteLLMGatewayError(GATEWAY_STATE_ALIAS_DENIED, denial_reason="Free text from upstream!")
    assert isinstance(error, ProviderRuntimeError)
    assert error.denial_reason == ""
    assert "upstream!" not in str(error)


@pytest.mark.parametrize(("exc", "error_class"), [
    (httpx.ReadTimeout("slow"), RUNTIME_ERROR_TIMEOUT),
    (httpx.ConnectError("closed"), RUNTIME_ERROR_UNREACHABLE),
    (None, RUNTIME_ERROR_UNREACHABLE),
])
def test_a_transport_failure_is_classified_by_its_type(exc, error_class):
    assert gateway_transport_error(exc).runtime_error_class == error_class


def test_an_alias_cost_contract_reports_prices_or_its_reference_never_both():
    priced = AliasCostContract(COST_SOURCE_CATALOG_PRICING, 3.0, 15.0, "", long_context_threshold_tokens=100,
                               long_context_factor=5.0)
    free = AliasCostContract(COST_SOURCE_GOVERNED_FREE, None, None, "GOV-1")
    assert priced.evidence()["cost_input_per_million_usd"] == 3.0
    assert "cost_contract_reference" not in priced.evidence()
    assert (priced.long_context_multiplier(100), priced.long_context_multiplier(101)) == (1.0, 5.0)
    assert free.evidence() == {"cost_source": COST_SOURCE_GOVERNED_FREE, "cost_contract_reference": "GOV-1"}


@pytest.mark.parametrize("config", [None, [], {}, {"litellm_gateway": "text"}])
def test_a_provider_config_without_a_gateway_section_has_none(config):
    assert gateway_config_section(config) is None


@pytest.mark.parametrize(("runtime", "expected"), [
    ({"driver": " LiteLLM_Gateway "}, True),
    ({"provider_name": "litellm_gateway"}, True),
    ({"driver": "openai", "provider_name": "litellm_gateway"}, False),
    (None, False),
])
def test_the_gateway_driver_is_read_from_the_runtime_target(runtime, expected):
    assert runtime_uses_gateway_driver(runtime) is expected


@pytest.mark.parametrize(("section", "expected"), [
    ({"classification": " Internal "}, "internal"), ({}, ""), ("internal", ""), (None, ""),
])
def test_a_declared_classification_is_read_without_judging_it(section, expected):
    assert declared_classification(section) == expected


def test_an_unregistered_dispatch_owner_is_refused():
    with pytest.raises(Exception, match="Unregistered provider-dispatch owner"):
        dispatch_owner("nobody")
