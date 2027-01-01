"""Fill a gateway row's missing price from the cost contract its alias declares."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.audit_trail.config_changes import record_admin_config_audit

from ...models import LLMModel, LLMProvider
from ..gateway_contract.alias_cost import resolve_cost_contract
from ..model_cost.contract import governed_cost_source_is_trusted
from ..model_cost.price_edit import PRICE_FIELDS, model_price_snapshot
from ..model_cost.pricing import apply_model_pricing_update, resolve_cost_contract_pricing
from .alias_mirror import alias_entries

AUDIT_PRICING_RECONCILED = "admin.model_catalog.pricing_reconciled"


def fill_missing_gateway_pricing(provider: LLMProvider, model: LLMModel) -> bool:
    if not governed_cost_source_is_trusted(provider.driver):
        return False
    # Any stored price, an explicit zero included, may be an admin's: only a row without one is filled.
    if any(getattr(model, field) is not None for field in PRICE_FIELDS):
        return False
    entry = alias_entries(provider).get(model.model_id)
    contract, _denial = resolve_cost_contract(entry.get("cost") if isinstance(entry, dict) else None)
    # A missing or invalid contract leaves the row unpriced; the catalog already shows the alias as incomplete.
    if contract is None or model.cost_source not in (None, contract.source):
        return False
    before = model_price_snapshot(model)
    apply_model_pricing_update(model, resolve_cost_contract_pricing(contract.catalog_payload()))
    return model_price_snapshot(model) != before


def reconcile_gateway_pricing(db: AsyncSession, provider: LLMProvider, model: LLMModel, *, actor_id: str) -> bool:
    # Fill the price of a stored row and audit it.

    before = model_price_snapshot(model)
    if not fill_missing_gateway_pricing(provider, model):
        return False
    record_admin_config_audit(db, actor_user_id=actor_id, action=AUDIT_PRICING_RECONCILED,
                              resource_type="model_catalog_model", resource_id=model.id,
                              project_id=provider.project_id, before=before, after=model_price_snapshot(model),
                              details={"provider_id": provider.id, "alias": model.model_id})
    return True


__all__ = ["AUDIT_PRICING_RECONCILED", "fill_missing_gateway_pricing", "reconcile_gateway_pricing"]
