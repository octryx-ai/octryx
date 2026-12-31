from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from sqlalchemy import select

from app.models import AuditLog, LLMModel, LLMProvider, User
from app.services.data_classification.instance_default import forget_admin_default, instance_default_for
from app.services.model_catalog.default_clearance import AUDIT_ACTION, cleared_level
from app.services.model_catalog.update import update_catalog_model
from app.services.model_selection import platform_order
from app.services.system_config.values import set_system_config_value

pytestmark = pytest.mark.asyncio
DEFAULT_KEY = "knowledge.default_data_classification"


@pytest.fixture(autouse=True)
def known_default_reset() -> Iterator[None]:
    # instance_default_for remembers an admin-set default per process; no test may leave one behind.
    yield
    forget_admin_default()


async def save_order(db, **order) -> None:
    # As the admin route saves it: with the Instance default in force.
    instance_default, _state, _source = await instance_default_for(db)
    await platform_order.save_order(db, instance_default=instance_default, **order)


async def _models(db, *clearances: str | None) -> list[LLMModel]:
    provider = LLMProvider(name=f"p-{uuid.uuid4().hex[:6]}", driver="bedrock_api", display_name="Provider One",
                           is_active=True)
    db.add(provider)
    await db.flush()
    rows = [LLMModel(provider_id=provider.id, model_id=f"route-{index}-{uuid.uuid4().hex[:4]}", display_name="Route",
                     is_active=True, cleared_up_to=cleared) for index, cleared in enumerate(clearances)]
    db.add_all(rows)
    await db.commit()
    return rows


async def _admin_id(db) -> str:
    return (await db.execute(select(User.id).where(User.username == "admin"))).scalar_one()


async def test_a_new_default_is_cleared_up_to_the_instance_default_and_the_next_one_stays_as_it_is(db):
    default, second = await _models(db, None, None)
    admin = await _admin_id(db)
    await save_order(db, model_keys=[default.catalog_key, second.catalog_key], fallback="next", actor_id=admin)
    await db.commit()
    assert ((await db.get(LLMModel, default.id)).cleared_up_to, (await db.get(LLMModel, second.id)).cleared_up_to) == (
        "internal", None)  # no instance default set: the built-in preset
    audit = (await db.execute(select(AuditLog).where(AuditLog.action == AUDIT_ACTION))).scalar_one()
    assert (audit.resource_id, audit.user_id) == (default.id, admin)


async def test_the_instance_default_decides_the_level_and_an_admins_clearance_is_never_changed(db):
    await set_system_config_value(db, key=DEFAULT_KEY, value="confidential")
    uncleared, chosen = await _models(db, None, "public")
    admin = await _admin_id(db)
    await save_order(db, model_keys=[uncleared.catalog_key], fallback="next", actor_id=admin)
    await db.commit()
    assert (await db.get(LLMModel, uncleared.id)).cleared_up_to == "confidential"
    await save_order(db, model_keys=[chosen.catalog_key], fallback="next", actor_id=admin)
    await db.commit()
    assert (await db.get(LLMModel, chosen.id)).cleared_up_to == "public"


async def test_an_admins_explicit_not_cleared_sticks_through_an_order_save(db):
    (default,) = await _models(db, "internal")
    admin = await _admin_id(db)
    await update_catalog_model(db, model_id=default.id, payload={"cleared_up_to": None}, actor_id=admin)
    await db.commit()
    await save_order(db, model_keys=[default.catalog_key], fallback="next", actor_id=admin)
    await db.commit()
    row = await db.get(LLMModel, default.id)
    assert (row.cleared_up_to, row.clearance_withdrawn) == (None, True)
    await update_catalog_model(db, model_id=default.id, payload={"cleared_up_to": "public"}, actor_id=admin)
    assert (await db.get(LLMModel, default.id)).clearance_withdrawn is False  # a level set again ends the withdrawal


async def test_an_instance_default_of_none_clears_nothing(db):
    await set_system_config_value(db, key=DEFAULT_KEY, value="none")
    (default,) = await _models(db, None)
    await save_order(db, model_keys=[default.catalog_key], fallback="next", actor_id=await _admin_id(db))
    await db.commit()
    assert (await db.get(LLMModel, default.id)).cleared_up_to is None


async def test_a_gateway_alias_is_never_cleared_above_the_class_it_declares(db):
    from app.services.gateway_contract.alias_catalog import GATEWAY_CONFIG_KEY
    from app.services.model_catalog.alias_mirror import alias_entries

    await set_system_config_value(db, key=DEFAULT_KEY, value="confidential")
    alias = f"route-{uuid.uuid4().hex[:6]}"
    gateway = LLMProvider(name=f"g-{uuid.uuid4().hex[:6]}", driver="litellm_gateway", is_active=True, config_json={
        GATEWAY_CONFIG_KEY: {"aliases": {alias: {"model_group": alias, "data_policy_class": "public"}}}})
    db.add(gateway)
    await db.flush()
    row = LLMModel(provider_id=gateway.id, model_id=alias, display_name=alias, is_active=True)
    db.add(row)
    await db.commit()
    await save_order(db, model_keys=[row.catalog_key], fallback="next", actor_id=await _admin_id(db))
    await db.commit()
    assert (await db.get(LLMModel, row.id)).cleared_up_to == "public"
    assert alias_entries(await db.get(LLMProvider, gateway.id))[alias]["data_policy_class"] == "public"


def test_a_default_above_what_a_model_may_be_cleared_for_takes_the_highest_model_level():
    from app.services.model_catalog.clearance import CLEARANCE_LEVELS

    assert cleared_level("secret") == CLEARANCE_LEVELS[-1] and cleared_level("internal") == "internal"
    assert cleared_level(None) is None


async def test_a_refusal_for_a_model_the_catalog_already_clears_is_not_named_as_not_cleared(db):
    from types import SimpleNamespace

    from app.services.model_access.policy import POLICY_REASON_CLASSIFICATION_ALIAS_NOT_ALLOWED
    from app.services.model_catalog.not_cleared import not_cleared
    from app.services.model_gateway.litellm.runtime_admission import ADMISSION_DENIAL_KEY
    from tests.factories import make_project

    gateway = LLMProvider(name=f"g-{uuid.uuid4().hex[:6]}", driver="litellm_gateway", is_active=True)
    db.add(gateway)
    await db.flush()
    db.add_all([LLMModel(provider_id=gateway.id, model_id=alias, display_name=alias, is_active=True, cleared_up_to=level)
                for alias, level in (("route-cleared", "confidential"), ("route-public", "public"))])
    project = await make_project(db, config={"data_policy": {"classification": "confidential"}})

    def refused(alias: str) -> SimpleNamespace:
        return SimpleNamespace(reason=POLICY_REASON_CLASSIFICATION_ALIAS_NOT_ALLOWED,
                               runtimes=({"model": alias, ADMISSION_DENIAL_KEY: {"reason": "denied"}},))

    assert await not_cleared(db, refused("route-cleared"), project.id) is None
    named = await not_cleared(db, refused("route-public"), project.id)
    assert (named.model, named.data_class) == ("route-public", "confidential")
