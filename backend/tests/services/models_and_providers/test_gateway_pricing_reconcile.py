"""A gateway row without a price takes its alias's declared cost contract; a stored price is never replaced."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models import AuditLog, LLMModel, LLMProvider, User
from app.services import provider as provider_services
from app.services.admin.provider.provider_model_edit import add_model
from app.services.model_catalog.pricing_reconcile import AUDIT_PRICING_RECONCILED, fill_missing_gateway_pricing
from app.services.model_catalog.sync import add_selected, sync_catalog
from app.services.model_cost.price_edit import model_price_snapshot
from tests.model_gateway.conftest import (
    ALIAS,
    GATEWAY_REPORTED_COST,
    GOVERNED_FREE_COST,
    alias_with_cost,
    gateway_provider,
)

CATALOG_COST = {"source": "catalog_pricing", "input_per_million_usd": 2.0, "output_per_million_usd": 8.0,
                "cache_read_per_million_usd": 0.2, "cache_write_per_million_usd": 2.5}
UNPRICED = {"pricing_input": None, "pricing_output": None, "pricing_cache_read": None, "pricing_cache_write": None,
            "cost_source": None}
PRICED = {"pricing_input": 2.0, "pricing_output": 8.0, "pricing_cache_read": 0.2, "pricing_cache_write": 2.5,
          "cost_source": "catalog_pricing"}


async def _no_kwargs(*_args, **_kwargs) -> dict:
    return {}


async def _admin_id(db) -> str:
    return (await db.execute(select(User.id).where(User.username == "admin"))).scalar_one()


async def _provider(db, cost=CATALOG_COST) -> LLMProvider:
    provider = gateway_provider(name=f"gateway-{uuid.uuid4().hex[:6]}", api_key_secret_ref=None,
                                config_json=alias_with_cost(cost))
    db.add(provider)
    await db.commit()
    return provider


async def _row(db, provider: LLMProvider, **values) -> LLMModel:
    model = LLMModel(provider_id=provider.id, model_id=ALIAS, display_name="Kept name", **values)
    db.add(model)
    await db.commit()
    return model


async def _audits(db, model: LLMModel) -> list[AuditLog]:
    return list((await db.execute(select(AuditLog).where(
        AuditLog.action == AUDIT_PRICING_RECONCILED, AuditLog.resource_id == model.id))).scalars())


@pytest.mark.parametrize(("cost", "expected"), [
    (CATALOG_COST, PRICED),
    (GOVERNED_FREE_COST, {**UNPRICED, "pricing_input": 0.0, "pricing_output": 0.0, "cost_source": "governed_free"}),
    (GATEWAY_REPORTED_COST, {**UNPRICED, "cost_source": "gateway_reported"}),
    (None, UNPRICED),
    ({"source": "governed_free"}, UNPRICED),
    ({"source": "catalog_pricing", "input_per_million_usd": 2.0, "output_per_million_usd": 0}, UNPRICED),
])
def test_only_a_valid_declared_contract_prices_a_row(cost, expected):
    model = LLMModel(model_id=ALIAS)

    changed = fill_missing_gateway_pricing(gateway_provider(config_json=alias_with_cost(cost)), model)

    assert model_price_snapshot(model) == expected and changed is (expected != UNPRICED)


@pytest.mark.parametrize("stored", [
    {"pricing_input": 5.0, "pricing_output": 9.0}, {"pricing_input": 0.0}, {"pricing_cache_read": 0.1},
    {"cost_source": "gateway_reported"},
])
def test_a_stored_price_or_another_cost_source_is_kept(stored):
    model = LLMModel(model_id=ALIAS, **stored)

    assert fill_missing_gateway_pricing(gateway_provider(config_json=alias_with_cost(CATALOG_COST)), model) is False
    assert model_price_snapshot(model) == {**UNPRICED, **stored}


def test_another_driver_cannot_declare_a_price():
    provider = gateway_provider(driver="openrouter_api", config_json=alias_with_cost(CATALOG_COST))
    model = LLMModel(model_id=ALIAS)

    assert fill_missing_gateway_pricing(provider, model) is False and model_price_snapshot(model) == UNPRICED


@pytest.mark.asyncio
async def test_catalog_sync_fills_a_missing_price_once_and_audits_it(db):
    provider = await _provider(db)
    model = await _row(db, provider, is_active=False, cleared_up_to="public")
    admin = await _admin_id(db)

    for _ in range(2):
        await sync_catalog(db, build_kwargs=_no_kwargs, actor_id=admin)
        await db.commit()

    assert model_price_snapshot(model) == PRICED
    assert (model.display_name, model.is_active, model.cleared_up_to) == ("Kept name", False, "public")
    (audit,) = await _audits(db, model)
    assert (audit.user_id, audit.project_id) == (admin, provider.project_id)
    assert (audit.details["before"], audit.details["after"]) == (UNPRICED, PRICED)


@pytest.mark.asyncio
async def test_catalog_sync_keeps_a_manual_price_without_an_audit(db):
    model = await _row(db, await _provider(db), pricing_input=5.0, pricing_output=9.0)

    await sync_catalog(db, build_kwargs=_no_kwargs, actor_id=await _admin_id(db))
    await db.commit()

    assert (model.pricing_input, model.pricing_output, model.cost_source) == (5.0, 9.0, None)
    assert await _audits(db, model) == []


@pytest.mark.asyncio
async def test_a_model_added_from_the_catalog_or_by_hand_starts_with_the_declared_price(db):
    admin = await _admin_id(db)
    selected, by_hand = await _provider(db), await _provider(db)

    (created,) = await add_selected(db, selected=[{"provider_id": selected.id, "model_id": ALIAS}],
                                    build_kwargs=_no_kwargs, actor_id=admin)
    await add_model(db, provider_id=by_hand.id, payload={"model_id": ALIAS}, actor_user_id=admin)

    added = (await db.execute(select(LLMModel).where(LLMModel.provider_id == by_hand.id))).scalar_one()
    assert model_price_snapshot(await db.get(LLMModel, created)) == PRICED
    assert model_price_snapshot(added) == PRICED


@pytest.mark.asyncio
async def test_provider_sync_prices_new_rows_and_changes_a_stored_row_only_for_a_person(db, monkeypatch):
    class Client:
        async def list_models(self):
            return [{"id": ALIAS}]

        async def close(self):
            return None

    monkeypatch.setattr(provider_services, "get_provider_client", lambda **_kwargs: Client())
    fresh, stored = await _provider(db), await _provider(db)
    model = await _row(db, stored)

    async def sync(provider_id: str, actor: str | None = None) -> None:
        await provider_services.sync_provider_models(
            db, provider_id=provider_id, build_provider_client_kwargs_async_func=_no_kwargs, actor_user_id=actor)

    await sync(fresh.id)
    await sync(stored.id)
    created = (await db.execute(select(LLMModel).where(LLMModel.provider_id == fresh.id))).scalar_one()
    assert model_price_snapshot(created) == PRICED and model_price_snapshot(model) == UNPRICED

    await sync(stored.id, await _admin_id(db))
    assert model_price_snapshot(model) == PRICED and len(await _audits(db, model)) == 1
