"""The record of one admitted gateway alias and the provider config section it is declared in."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from ..model_cost.contract import (
    COST_SOURCE_CATALOG_PRICING,
    COST_SOURCE_GATEWAY_REPORTED,
    COST_SOURCE_GOVERNED_FREE,
)
from ..model_cost.pricing import build_cost_contract_payload

GATEWAY_CONFIG_KEY = "litellm_gateway"

CAPABILITY_TOOLS = "tools"
CAPABILITY_STRUCTURED_OUTPUT = "structured_output"
CAPABILITY_REASONING = "reasoning"
CAPABILITY_VISION = "vision"
GATEWAY_CAPABILITIES = (
    CAPABILITY_TOOLS,
    CAPABILITY_STRUCTURED_OUTPUT,
    CAPABILITY_REASONING,
    CAPABILITY_VISION,
)


@dataclass(frozen=True, slots=True)
class AliasCostContract:
    source: str
    input_per_million_usd: float | None
    output_per_million_usd: float | None
    contract_reference: str
    # Optional prompt-cache rates (``catalog_pricing`` only). Without them a consumer that
    # sees cache token counts prices them at the input rate, which overstates cache reads.
    cache_read_per_million_usd: float | None = None
    cache_write_per_million_usd: float | None = None
    # Optional long-prompt rate card (e.g. a prompt over 100K tokens costs 5x every rate):
    # a call whose prompt (input + cache read + cache write) exceeds the threshold is charged ``factor`` times.
    long_context_threshold_tokens: int | None = None
    long_context_factor: float | None = None

    def long_context_multiplier(self, prompt_tokens: int) -> float:
        threshold, factor = self.long_context_threshold_tokens, self.long_context_factor
        return factor if threshold and factor and prompt_tokens > threshold else 1.0

    @property
    def gateway_reported(self) -> bool:
        return self.source == COST_SOURCE_GATEWAY_REPORTED

    @property
    def governed_free(self) -> bool:
        return self.source == COST_SOURCE_GOVERNED_FREE

    def evidence(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"cost_source": self.source}
        if self.source == COST_SOURCE_CATALOG_PRICING:
            payload["cost_input_per_million_usd"] = self.input_per_million_usd
            payload["cost_output_per_million_usd"] = self.output_per_million_usd
            if self.cache_read_per_million_usd is not None:
                payload["cost_cache_read_per_million_usd"] = self.cache_read_per_million_usd
                payload["cost_cache_write_per_million_usd"] = self.cache_write_per_million_usd
            if self.long_context_threshold_tokens:
                payload["cost_long_context_threshold_tokens"] = self.long_context_threshold_tokens
                payload["cost_long_context_factor"] = self.long_context_factor
        else:
            payload["cost_contract_reference"] = self.contract_reference
        return payload

    # Every source publishes a block, including the two that carry no price: that is what lets sync clear a price the
    # previous mode stored.
    def catalog_payload(self) -> dict[str, Any]:
        return build_cost_contract_payload(
            source=self.source,
            input_per_million_usd=self.input_per_million_usd,
            output_per_million_usd=self.output_per_million_usd,
            cache_read_per_million_usd=self.cache_read_per_million_usd,
            cache_write_per_million_usd=self.cache_write_per_million_usd,
        )


@dataclass(frozen=True, slots=True)
class AliasEntry:
    alias: str
    model_group: str
    context_limit: int
    data_policy_class: str
    requested_capabilities: frozenset[str]
    cost: AliasCostContract
    served_model_ids: frozenset[str] = frozenset()
    display_name: str = ""
    approved_data_categories: frozenset[str] = frozenset()
    # The answer budget the gateway asks for when a client sends none (Codex never does; LiteLLM/Bedrock then cut
    # at their own small default, e.g. Gemma 4 "Incomplete response, reason: max_output_tokens").
    max_output_tokens: int | None = None

    def evidence(self) -> dict[str, Any]:
        return {
            "alias": self.alias,
            "model_group": self.model_group,
            "context_limit": self.context_limit,
            "data_policy_class": self.data_policy_class,
            "requested_capabilities": sorted(self.requested_capabilities),
            **self.cost.evidence(),
        }


@dataclass(frozen=True, slots=True)
class AliasAdmission:
    alias: str
    entry: AliasEntry | None
    denial_reason: str

    @property
    def admitted(self) -> bool:
        return self.entry is not None


def gateway_config_section(config_json: Any) -> Mapping[str, Any] | None:
    if not isinstance(config_json, Mapping):
        return None
    section = config_json.get(GATEWAY_CONFIG_KEY)
    return section if isinstance(section, Mapping) else None


__all__ = [
    "CAPABILITY_REASONING",
    "CAPABILITY_STRUCTURED_OUTPUT",
    "CAPABILITY_TOOLS",
    "CAPABILITY_VISION",
    "GATEWAY_CAPABILITIES",
    "GATEWAY_CONFIG_KEY",
    "AliasAdmission",
    "AliasCostContract",
    "AliasEntry",
    "gateway_config_section",
]
