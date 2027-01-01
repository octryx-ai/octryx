"""The configuration store reads and writes real rows and agrees with the public system_config API."""

from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from app.models import ControlPlaneConfig, LLMModel, SystemConfig
from app.services import system_config
from app.services.config_contracts.seat_generation import CONFIG_KEY
from app.services.config_contracts.task_models import TASK_MODELS_KEY, TASK_SECURITY_REVIEW
from app.services.config_store.runtime_targets import order_targets
from app.services.config_store.seat_generation import seat_generation_allowed
from app.services.config_store.task_models import load_task_models, task_model_id
from app.services.config_store.values import get_system_config_value, set_system_config_value
from app.services.system_config import values


def test_the_public_api_is_the_store():
    assert system_config.get_system_config_value is values.get_system_config_value is get_system_config_value
    assert system_config.set_system_config_value is values.set_system_config_value is set_system_config_value


@pytest.mark.asyncio
async def test_a_value_is_created_updated_and_removed(db):
    await set_system_config_value(db, key="test.key", value=" one ", description="First")
    assert await get_system_config_value(db, "test.key") == "one"

    row = await set_system_config_value(db, key="test.key", value="two")
    assert (row.value, row.description) == ("two", "First")

    assert await set_system_config_value(db, key="test.key", value=" ") is None
    assert (await db.execute(select(SystemConfig).where(SystemConfig.key == "test.key"))).first() is None


@pytest.mark.asyncio
async def test_an_empty_row_is_absent_unless_the_reader_asks_for_it(db):
    db.add(SystemConfig(key="test.empty", value=" "))
    await db.commit()

    assert await get_system_config_value(db, "test.empty") is None
    assert await get_system_config_value(db, "test.empty", preserve_empty=True) == ""
    assert await get_system_config_value(db, "test.missing", preserve_empty=True) is None


@pytest.mark.asyncio
async def test_seat_generation_follows_the_stored_value(db):
    assert await seat_generation_allowed(db) is True

    await set_system_config_value(db, key=CONFIG_KEY, value="false")

    assert await seat_generation_allowed(db) is False
    assert (await system_config.get_agent_runtime_settings(db))["allow_seat_generation"] is False


@pytest.mark.asyncio
async def test_the_security_review_model_comes_from_its_task_model(db):
    model = (await db.execute(select(LLMModel).where(LLMModel.catalog_key.is_not(None)))).scalars().first()
    assert await task_model_id(db, TASK_SECURITY_REVIEW) == ""

    await set_system_config_value(db, key=TASK_MODELS_KEY, value=json.dumps({TASK_SECURITY_REVIEW: model.catalog_key}))

    assert await load_task_models(db) == {TASK_SECURITY_REVIEW: model.catalog_key}
    assert await task_model_id(db, TASK_SECURITY_REVIEW) == model.model_id
    assert (await system_config.get_agent_runtime_settings(db))["security_review_model"] == model.model_id


@pytest.mark.asyncio
async def test_a_task_model_that_no_longer_exists_is_empty(db):
    await set_system_config_value(db, key=TASK_MODELS_KEY, value=json.dumps({TASK_SECURITY_REVIEW: "gone/model"}))

    assert await task_model_id(db, TASK_SECURITY_REVIEW) == ""


@pytest.mark.asyncio
async def test_order_targets_follow_the_priority_of_the_active_config(db):
    targets = await order_targets(db)
    assert targets
    assert [target.priority for target in targets] == sorted(target.priority for target in targets)
    assert await system_config.get_agent_default_model(db) == targets[0].model_id

    for config in (await db.execute(select(ControlPlaneConfig))).scalars():
        config.is_active = False
    await db.commit()

    assert await order_targets(db) == []
    assert await system_config.get_agent_default_model(db) == ""
