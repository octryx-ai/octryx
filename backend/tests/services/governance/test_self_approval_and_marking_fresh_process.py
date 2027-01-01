"""Self-approval and output marking work in a process that loaded only their own module: no ``app.main``, no binding."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[3]
# The entry module is imported first and alone; models and the database come after it.
PROLOGUE = """
import asyncio
import sys
from types import SimpleNamespace
import {entry} as entry
STARTERS = ("app.main", "app.worker_main")
assert not [name for name in STARTERS if name in sys.modules]
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import StaticPool
from app.db import Base
from app.models import Approval, AuditLog, Project, User
from app.models.runtime.code_intelligence import CodeRepository
from app.services.data_access import PlatformMaintenance, set_viewer


async def run(scenario):
    set_viewer(PlatformMaintenance(reason="fresh process test", caller="tests"))
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with AsyncSession(engine, expire_on_commit=False) as db:
        people = [User(username=name, display_name=name.title(), email=f"{{name}}@example.com", password_hash="x",
                       is_active=True) for name in ("author", "second")]
        db.add_all(people)
        await db.flush()
        await scenario(db, *people)
    await engine.dispose()
    assert not [name for name in STARTERS if name in sys.modules]
    print("scenario done")
"""
START = "\n\nasyncio.run(run(scenario))\n"
SELF_APPROVAL = """
async def scenario(db, author, second):
    from app.services.governance.approval_rule import set_approval_rule
    from app.services.governance.four_eyes import SelfApprovalRefusedError

    async def refusal(approval_id, actor):
        try:
            await entry.self_approve_review(db, approval_id, actor_id=actor.id)
        except SelfApprovalRefusedError as error:
            return error.code
        raise AssertionError("not refused")

    approval = Approval(requested_by=author.id, action="policy_set.publish:test", status="pending")
    db.add(approval)
    await db.commit()
    assert await refusal(None, author) == await refusal("unknown", author) == "review_approval_missing"
    assert await refusal(approval.id, author) == "self_approval_not_allowed"
    await set_approval_rule(db, rule="single_admin", actor_id=author.id)
    assert await refusal(approval.id, second) == "self_approval_not_allowed"
    assert (approval.status, approval.approved_by) == ("pending", None)
    assert await entry.self_approve_review(db, approval.id, actor_id=author.id) == approval.id
    await db.refresh(approval)
    assert (approval.status, approval.approved_by) == ("approved", author.id)
    assert await refusal(approval.id, author) == "approval_not_pending"
"""
FOUR_EYES = """
async def scenario(db, author, second):
    assert (await entry.decide_four_eyes(db, author.id, second.id)).status == "approved"
    assert (await entry.decide_four_eyes(db, author.id, author.id)).status == "invalid_self_approval"
    from app.services.governance.approval_rule import set_approval_rule
    await set_approval_rule(db, rule="single_admin", actor_id=author.id)
    assert (await entry.decide_four_eyes(db, author.id, author.id)).status == "approved_self_approval"
"""
PROMPT_PUBLISH = """
async def scenario(db, author, _second):
    from app.services.approval_resolution.self_approval import self_approve_review
    from app.models import Role, UserRole
    from app.services.governance.approval_rule import set_approval_rule

    role = Role(name="admin")
    db.add(role)
    await db.flush()
    db.add(UserRole(user_id=author.id, role_id=role.id))
    await db.flush()
    _template, version = await entry.create_draft(
        db, key="secure_work.gateway.deny.path_denied", scope_type="global", scope_id=None,
        body="Reviewed: {tool} is outside the allowed paths ({rule_id}).", change_note="", user=author)
    await entry.submit_for_review(db, version_id=version.id, user=author)

    async def publish(**options):
        return await entry.publish(db, version_id=version.id, user=author, approval_id=None, **options)

    for options in ({}, {"self_approve": self_approve_review}):
        try:
            await publish(**options)
        except entry.PromptCatalogRefusal:
            continue
        raise AssertionError("published without an approval")
    await set_approval_rule(db, rule="single_admin", actor_id=author.id)
    published, gate = await publish(self_approve=self_approve_review)
    assert (published.state, gate["approval_mode"]) == ("published", "self")
"""
TOOL_MARKING = """
async def scenario(db, author, _second):
    async def sent(user_id):
        context = SimpleNamespace(db=db, session_id=None, user_id=user_id, turn_model="model-x")
        return (await entry.marked_arguments("add_jira_comment", {"body": "Text."}, context))["body"]

    marked = await sent(author.id)
    assert marked != "Text." and "Author" in marked and "model-x" in marked
    assert await sent("unknown") == "Text."
"""
BOT_MARKING = """
async def scenario(db, author, second):
    second.account_type = "review_bot_service"
    project = Project(name="Pay")
    db.add(project)
    await db.flush()
    record = CodeRepository(project_id=project.id, provider="github", name="acme/pay", repo_root="/tmp/none",
                            is_active=True)
    db.add(record)
    await db.flush()
    db.add(AuditLog(user_id=author.id, action="pr_review_bot.settings_changed", resource_type="code_repository",
                    resource_id=record.id, details={"settings": {"trigger": "webhook"}}))
    await db.flush()

    def bot_run(repository):
        return SimpleNamespace(id="run-1", project_id=project.id, repository=repository, requested_by=second.id,
                               responsible_user_id=None, context={}, work_item_id=None, ticket_key="PAY-1")

    facts = await entry.run_marking_facts(db, bot_run("github:acme/pay"))
    assert (facts.responsible, facts.run_key) == ("Author", "PAY-1")
    assert await entry.run_marking_facts(db, bot_run("github:acme/other")) is None
    assert not [name for name in sys.modules if name.startswith("app.services.pr_review_bot")]
"""


def _run_fresh(entry: str, scenario: str) -> None:
    # The development exception of a local .env must not decide these cases.
    environment = {**os.environ, "FOUR_EYES_DEV_SELF_APPROVAL": "false"}
    done = subprocess.run([sys.executable, "-c", PROLOGUE.format(entry=entry) + scenario + START], cwd=BACKEND,
                          env=environment, capture_output=True, text=True, timeout=120, check=False)
    assert done.returncode == 0, done.stderr[-3000:]
    assert done.stdout.splitlines()[-1] == "scenario done"


@pytest.mark.parametrize(("entry", "scenario"), [
    pytest.param("app.services.approval_resolution.self_approval", SELF_APPROVAL, id="self-approval"),
    pytest.param("app.services.governance.four_eyes", FOUR_EYES, id="four-eyes"),
    pytest.param("app.services.prompt_catalog.lifecycle", PROMPT_PUBLISH, id="prompt-publish"),
    pytest.param("app.services.ai_marking_tools", TOOL_MARKING, id="tool-marking"),
    pytest.param("app.services.ai_marking", BOT_MARKING, id="review-bot-marking"),
])
def test_the_module_alone_does_its_work(entry, scenario):
    _run_fresh(entry, scenario)


@pytest.mark.parametrize("module", [
    "model_policy.policies", "instructions.review", "skill_catalog.lifecycle", "policy_engine.store_publish",
    "pr_review_bot.settings", "pr_review_bot.starter", "workflow_runs.platform.repo_ref"])
def test_each_caller_loads_alone(module):
    done = subprocess.run([sys.executable, "-c", f"import app.services.{module}"], cwd=BACKEND, capture_output=True,
                          text=True, timeout=120, check=False)
    assert done.returncode == 0, done.stderr[-3000:]
