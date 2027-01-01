"""A Work Plan answer that is refused although its usage was reported is recorded once and survives the rollback."""

from __future__ import annotations

import json
from functools import partial
from typing import Any

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.runtime.runtime_chat import chat_with_runtime_fallback
from app.agent.runtime.runtime_fallback import RuntimeFallbackError
from app.models import AuditLog, User, WorkChangePlan, WorkItem
from app.services.secure_work.plans import clarification_answers, refused_answer
from app.services.secure_work.plans.clarification_answers import answer_plan_clarifications
from app.services.secure_work.plans.llm_work_plan import generate_llm_work_plan

pytestmark = pytest.mark.committed_db

REFUSED = "secure_work.llm_work_plan_refused"
GENERATED = "secure_work.llm_work_plan_generated"
USAGE = {"prompt_tokens": 100, "completion_tokens": 50, "cost": 0.25}
PLAN = json.dumps({"title": "Plan", "plan_type": "analysis", "open_questions": []})
PRIVATE_TEXT = "private model text"


class Provider:
    def __init__(self, content: str, usage: dict[str, Any] | None) -> None:
        self.answer = {"content": content, "tool_calls": None, "usage": usage}
        self.calls = 0

    def __call__(self, **_kwargs: Any) -> Provider:
        return self

    async def chat(self, **_kwargs: Any) -> dict[str, Any]:
        self.calls += 1
        return self.answer

    async def close(self) -> None:
        return None


def runtimes(target_id: str | None = "target-1"):
    async def resolve(_db, *, runtime_target_id=None):
        return [{"target_id": target_id, "provider_id": "provider-1", "provider_name": "bedrock",
                 "model": "planning-model", "priority": 1}]

    return resolve


async def seed_item(db) -> WorkItem:
    item = WorkItem(source_type="manual", source_instance="test", source_key="ACME-1", title="Refused answers")
    db.add(item)
    await db.commit()
    return item


async def generate(db, item: WorkItem, user: User, provider: Provider, target_id: str | None = "target-1"):
    return await generate_llm_work_plan(
        db, work_item_id=item.id, current_user=user, payload={},
        chat_func=partial(chat_with_runtime_fallback, get_provider_func=provider),
        runtime_resolver_func=runtimes(target_id))


async def usage_rows(db, item_id: str) -> list[AuditLog]:
    rows = await db.scalars(select(AuditLog).where(AuditLog.resource_id == item_id))
    return [row for row in rows if "usage" in (row.details or {})]


def assert_charged(row: AuditLog, action: str) -> None:
    usage = row.details["usage"]
    assert row.action == action
    assert (usage["provider"], usage["model"]) == ("bedrock", "planning-model")
    assert (usage["tokens_in"], usage["tokens_out"], usage["total_tokens"]) == (100, 50, 150)
    assert usage["estimated_cost"] == 0.25


async def test_a_billed_empty_answer_is_recorded_once_after_the_rollback(db, auth_user):
    item, provider = await seed_item(db), Provider(" ", dict(USAGE))
    item_id, user_id = item.id, auth_user.id
    with pytest.raises(RuntimeFallbackError):
        await generate(db, item, auth_user, provider)
    await db.rollback()
    [row] = await usage_rows(db, item_id)
    assert_charged(row, REFUSED)
    assert row.user_id == user_id
    assert row.details["attempt_id"]
    assert provider.calls == 1
    assert (await db.scalars(select(WorkChangePlan).where(WorkChangePlan.work_item_id == item_id))).all() == []


@pytest.mark.parametrize(("content", "target_id"), [(" ", None), (PRIVATE_TEXT, "target-1"), ("[]", "target-1")],
                         ids=["empty", "not-json", "not-an-object"])
async def test_a_billed_answer_the_parser_refuses_is_recorded_once(db, auth_user, content, target_id):
    item, provider = await seed_item(db), Provider(content, dict(USAGE))
    item_id = item.id
    with pytest.raises(HTTPException) as refused:
        await generate(db, item, auth_user, provider, target_id)
    assert refused.value.status_code == 502
    await db.rollback()
    [row] = await usage_rows(db, item_id)
    assert_charged(row, REFUSED)
    assert PRIVATE_TEXT not in json.dumps(row.details)


async def test_a_billed_empty_clarification_answer_is_recorded_once(db, auth_user):
    item = await seed_item(db)
    plan = WorkChangePlan(work_item_id=item.id, version=1, status="needs_clarification", title="Source",
                          open_questions_json=["Which environment?"], created_by=auth_user.id)
    db.add(plan)
    await db.commit()
    item_id = item.id
    with pytest.raises(HTTPException) as refused:
        await answer_plan_clarifications(
            db, change_plan_id=plan.id, current_user=auth_user, expected_latest_version=1,
            answers=[{"question_index": 0, "question": "Which environment?", "answer": "Test"}],
            chat_func=partial(chat_with_runtime_fallback, get_provider_func=Provider("", dict(USAGE))),
            runtime_resolver_func=runtimes())
    assert refused.value.status_code == 503
    await db.rollback()
    [row] = await usage_rows(db, item_id)
    assert_charged(row, REFUSED)


async def seed_source(db, user: User) -> tuple[WorkItem, WorkChangePlan]:
    item = await seed_item(db)
    plan = WorkChangePlan(work_item_id=item.id, version=1, status="needs_clarification", title="Source",
                          open_questions_json=["Which environment?"], created_by=user.id)
    db.add(plan)
    await db.commit()
    return item, plan


async def answer(db, plan: WorkChangePlan, user: User, *, during=None):
    chat = partial(chat_with_runtime_fallback, get_provider_func=Provider(PLAN, dict(USAGE)))

    async def chat_then_change(*args, **kwargs):
        result = await chat(*args, **kwargs)
        if during is not None:
            await during()
        return result

    return await answer_plan_clarifications(
        db, change_plan_id=plan.id, current_user=user, expected_latest_version=1,
        answers=[{"question_index": 0, "question": "Which environment?", "answer": PRIVATE_TEXT}],
        chat_func=chat_then_change, runtime_resolver_func=runtimes())


async def commit_competing_version(db, item_id: str, user_id: str) -> None:
    async with AsyncSession(db.bind) as other:
        other.add(WorkChangePlan(work_item_id=item_id, version=2, status="ready_for_review", title="Competing",
                                 created_by=user_id))
        await other.commit()


async def assert_only_the_refusal_is_charged(db, item_id: str) -> None:
    await db.rollback()
    [row] = await usage_rows(db, item_id)
    assert_charged(row, REFUSED)
    assert PRIVATE_TEXT not in json.dumps(row.details)
    plans = await db.execute(select(WorkChangePlan.version, WorkChangePlan.status)
                             .where(WorkChangePlan.work_item_id == item_id).order_by(WorkChangePlan.version))
    assert [tuple(plan) for plan in plans] == [(1, "needs_clarification"), (2, "ready_for_review")]


async def test_a_valid_answer_to_a_plan_changed_meanwhile_is_recorded_once(db, auth_user):
    item, plan = await seed_source(db, auth_user)
    item_id = item.id
    with pytest.raises(HTTPException) as refused:
        await answer(db, plan, auth_user, during=partial(commit_competing_version, db, item_id, auth_user.id))
    assert refused.value.status_code == 409
    assert refused.value.detail.startswith("plan_changed_during_generation: ")
    await assert_only_the_refusal_is_charged(db, item_id)


async def test_a_valid_answer_losing_the_version_race_is_recorded_once(db, auth_user, monkeypatch):
    item, plan = await seed_source(db, auth_user)
    item_id, user_id = item.id, auth_user.id
    store = clarification_answers.store_llm_work_plan

    async def store_after_a_competing_commit(*args, **kwargs):
        await commit_competing_version(db, item_id, user_id)
        return await store(*args, **kwargs)

    monkeypatch.setattr(clarification_answers, "store_llm_work_plan", store_after_a_competing_commit)
    with pytest.raises(HTTPException) as refused:
        await answer(db, plan, auth_user)
    assert refused.value.status_code == 409
    assert refused.value.detail.startswith("plan_version_conflict: ")
    await assert_only_the_refusal_is_charged(db, item_id)


async def test_a_successful_revision_is_charged_only_once(db, auth_user):
    item, plan = await seed_source(db, auth_user)
    await answer(db, plan, auth_user)
    await db.commit()
    [row] = await usage_rows(db, item.id)
    assert_charged(row, clarification_answers.AUDIT_ACTION)


async def test_a_successful_plan_is_charged_only_once(db, auth_user):
    item = await seed_item(db)
    await generate(db, item, auth_user, Provider(PLAN, dict(USAGE)))
    await db.commit()
    [row] = await usage_rows(db, item.id)
    assert_charged(row, GENERATED)


@pytest.mark.parametrize("usage", [None, {}, {"prompt_tokens": 0, "completion_tokens": 0}])
@pytest.mark.parametrize("content", ["", "not json"])
async def test_a_refused_answer_without_usage_records_no_charge(db, auth_user, content, usage):
    item = await seed_item(db)
    item_id = item.id
    with pytest.raises((RuntimeFallbackError, HTTPException)):
        await generate(db, item, auth_user, Provider(content, usage))
    await db.rollback()
    assert await usage_rows(db, item_id) == []


async def test_a_failed_usage_write_keeps_the_refusal(db, auth_user, monkeypatch):
    async def broken(*_args, **_kwargs):
        raise SQLAlchemyError("ledger down")

    monkeypatch.setattr(refused_answer, "_llm_usage_summary", broken)
    with pytest.raises(RuntimeFallbackError):
        await generate(db, await seed_item(db), auth_user, Provider("", dict(USAGE)))
