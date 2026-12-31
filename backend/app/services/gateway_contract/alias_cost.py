"""Cost admission for a gateway alias."""

from collections.abc import Mapping
from typing import Any

from ..model_cost.contract import COST_SOURCE_GATEWAY_REPORTED, COST_SOURCE_GOVERNED_FREE, COST_SOURCES
from .alias_entry import AliasCostContract

ALIAS_DENIAL_COST_CONTRACT_MISSING = "alias_cost_contract_missing"
ALIAS_DENIAL_COST_SOURCE_UNKNOWN = "alias_cost_source_unknown"
ALIAS_DENIAL_COST_REFERENCE_MISSING = "alias_cost_contract_reference_missing"
ALIAS_DENIAL_COST_PRICING_INVALID = "alias_cost_pricing_invalid"
ALIAS_DENIAL_COST_PRICING_NOT_BILLABLE = "alias_cost_pricing_not_billable"


def _finite_rate(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        rate = float(value)
    except (OverflowError, ValueError):
        return None
    if rate != rate or rate in (float("inf"), float("-inf")) or rate < 0.0:
        return None
    return rate


def resolve_cost_contract(raw: Any) -> tuple[AliasCostContract | None, str]:
    if not isinstance(raw, Mapping):
        return None, ALIAS_DENIAL_COST_CONTRACT_MISSING
    source = str(raw.get("source") or "").strip().lower()
    if not source:
        return None, ALIAS_DENIAL_COST_CONTRACT_MISSING
    if source not in COST_SOURCES:
        return None, ALIAS_DENIAL_COST_SOURCE_UNKNOWN
    if source in (COST_SOURCE_GATEWAY_REPORTED, COST_SOURCE_GOVERNED_FREE):
        # Both contracts are a governance statement about who owns the price,
        # so both must name the record that statement lives in.
        reference = str(raw.get("contract_reference") or "").strip()
        if not reference:
            return None, ALIAS_DENIAL_COST_REFERENCE_MISSING
        return AliasCostContract(source, None, None, reference), ""
    input_price = _finite_rate(raw.get("input_per_million_usd"))
    output_price = _finite_rate(raw.get("output_per_million_usd"))
    if input_price is None or output_price is None:
        return None, ALIAS_DENIAL_COST_PRICING_INVALID
    if input_price <= 0.0 or output_price <= 0.0:
        # Every required rate must be strictly positive, not just their sum: a
        # zero rate bills its own tokens at nothing while the alias still claims
        # ``catalog_pricing``, so a budget guard sees a price that is only
        # partly real. If the model really is free, it must say so explicitly.
        return None, ALIAS_DENIAL_COST_PRICING_NOT_BILLABLE
    # Cache rates come as a pair or not at all; a present rate must be strictly positive.
    long_context, denial = _long_context(raw)
    if denial:
        return None, denial
    raw_read, raw_write = raw.get("cache_read_per_million_usd"), raw.get("cache_write_per_million_usd")
    if raw_read is None and raw_write is None:
        return AliasCostContract(source, input_price, output_price, "", None, None, *long_context), ""
    cache_read, cache_write = _finite_rate(raw_read), _finite_rate(raw_write)
    if cache_read is None or cache_write is None:
        return None, ALIAS_DENIAL_COST_PRICING_INVALID
    if cache_read <= 0.0 or cache_write <= 0.0:
        return None, ALIAS_DENIAL_COST_PRICING_NOT_BILLABLE
    return AliasCostContract(source, input_price, output_price, "", cache_read, cache_write, *long_context), ""


def _long_context(raw: Mapping[str, Any]) -> tuple[tuple[int | None, float | None], str]:
    raw_threshold, raw_factor = raw.get("long_context_threshold_tokens"), raw.get("long_context_factor")
    if raw_threshold is None and raw_factor is None:
        return (None, None), ""
    factor = _finite_rate(raw_factor)
    if isinstance(raw_threshold, bool) or not isinstance(raw_threshold, int) or raw_threshold <= 0 \
            or factor is None or factor < 1.0:
        return (None, None), ALIAS_DENIAL_COST_PRICING_INVALID
    return (raw_threshold, factor), ""
