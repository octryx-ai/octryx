"""The narrow contracts between webhooks, invocations, clarifications, team notifications, attention and proposals."""

from __future__ import annotations

import ast
import asyncio
import logging
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import BackgroundWorkerRunState, Session, Team, TeamMember, TeamProject, User
from app.services import attention_nudges, durable_process_runtime, notification_quiet_hours
from app.services.attention import quiet_hours, stream
from app.services.clarification_service import create_clarification_question
from app.services.outbound_webhook import OutboundWebhookWorker
from app.services.persistent_process_runtime import service as persistent_process_runtime
from app.services.team_notification import grant_team_project, update_notification_preferences

SERVICES = Path(__file__).resolve().parents[3] / "app" / "services"
PROCESS_RUNTIMES = (persistent_process_runtime, durable_process_runtime)


def _imported(path: Path) -> set[str]:
    # Every module a file imports, inside functions too, as an absolute name.
    package = ["app", "services", *path.relative_to(SERVICES).parts[:-1]]
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text("utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = [*package[: len(package) - node.level + 1], *(node.module or "").split(".")] if node.level \
                else str(node.module).split(".")
            name = ".".join(part for part in base if part)
            found.update({name, *(f"{name}.{alias.name}" for alias in node.names)})
    return found


def _files(owner: str) -> list[Path]:
    single = SERVICES / f"{owner}.py"
    return [single] if single.exists() else sorted((SERVICES / owner).rglob("*.py"))


@pytest.mark.parametrize(("source", "target"), [
    ("outbound_webhook", "workspace_integrations"),
    ("clarification_service", "attention"),
    ("team_notification", "attention"),
    ("team_notification", "check_proposals"),
])
def test_the_removed_dependency_stays_removed(source, target):
    files, name = _files(source), f"app.services.{target}"
    assert files
    assert [(path.name, module) for path in files for module in _imported(path)
            if module == name or module.startswith(name + ".")] == []


@pytest.mark.parametrize("contract", ["attention_nudges", "notification_quiet_hours"])
def test_a_contract_module_depends_on_no_other_app_module(contract):
    assert [module for module in _imported(SERVICES / f"{contract}.py") if module.split(".")[0] == "app"] == []


def test_the_attention_api_and_the_contracts_are_the_same_objects():
    assert stream.user_stream_manager is attention_nudges.user_stream_manager
    assert stream.nudge_after_commit is attention_nudges.nudge_after_commit
    assert quiet_hours.QuietHoursError is notification_quiet_hours.QuietHoursError


class _Socket:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def accept(self) -> None:
        return None

    async def send_json(self, data: dict) -> None:
        self.sent.append(data)


async def _ask(db, user_id: str, question_id: str) -> None:
    await create_clarification_question(db, session_id="contract-session", project_id=None, run_id=None,
                                        question_id=question_id, question_text="Which one?", requested_by=user_id)


@pytest.mark.asyncio
async def test_a_question_nudges_its_requester_only_after_the_commit(db, auth_user):
    user_id, socket = auth_user.id, _Socket()
    db.add(Session(id="contract-session", user_id=user_id, origin="chat", status="active"))
    await db.commit()
    await stream.user_stream_manager.connect(user_id, socket)
    try:
        await _ask(db, user_id, "rolled-back")
        await db.rollback()
        await _ask(db, user_id, "kept")
        await asyncio.sleep(0)
        assert socket.sent == [{"type": "connected"}]
        await db.commit()
        await asyncio.sleep(0.05)
        assert socket.sent[1:] == [{"type": "attention_changed", "event": "question"}]
    finally:
        stream.user_stream_manager.clear()


@pytest.mark.asyncio
async def test_quiet_hours_are_stored_normalized_and_an_invalid_value_is_refused(db, auth_user):
    stored = await update_notification_preferences(db, current_user=auth_user, quiet_hours={"enabled": True})
    assert stored["quiet_hours"] == {**notification_quiet_hours.DEFAULT, "enabled": True}
    with pytest.raises(quiet_hours.QuietHoursError):
        await update_notification_preferences(db, current_user=auth_user, quiet_hours={"start": "25:00"})


@pytest.mark.asyncio
async def test_a_team_is_linked_only_when_the_injected_approval_admits_the_person(db, auth_user):
    from tests.knowledge_evidence_seed_support import seed_workspace

    workspace_id = await seed_workspace(db)
    team = Team(name="Contract team", created_by=auth_user.id)
    db.add(team)
    await db.flush()
    db.add(TeamMember(team_id=team.id, user_id=auth_user.id, role="owner"))
    await db.commit()
    asked: list[tuple[str, str]] = []

    def answering(answer: bool):
        async def may_approve(_db: AsyncSession, user: User, project_id: str) -> bool:
            asked.append((user.id, project_id))
            return answer
        return may_approve

    link = {"team_id": team.id, "current_user": auth_user, "project_id": workspace_id, "role": "member"}
    links = select(TeamProject).where(TeamProject.team_id == team.id)
    with pytest.raises(HTTPException) as refused:
        await grant_team_project(db, **link, may_approve=answering(False))
    assert refused.value.status_code == 403
    assert (await db.execute(links)).scalars().all() == []
    assert (await grant_team_project(db, **link, may_approve=answering(True)))["project_count"] == 1
    assert asked == [(auth_user.id, workspace_id)] * 2
    with pytest.raises(TypeError):  # no approval wired: never linked by default
        await grant_team_project(db, **link)


@pytest.mark.asyncio
async def test_the_workspaces_own_approver_rule_fits_the_approval_contract(db):
    from app.services.check_proposals.approver import may_approve
    from tests.knowledge_evidence_seed_support import seed_member, seed_workspace

    workspace_id = await seed_workspace(db)
    people = {role: await seed_member(db, workspace_id=workspace_id, role=role) for role in ("owner", "member")}
    team = Team(name="Approver team", created_by=people["owner"])
    db.add(team)
    await db.flush()
    db.add_all([TeamMember(team_id=team.id, user_id=user_id, role="admin") for user_id in people.values()])
    await db.commit()

    link = {"team_id": team.id, "project_id": workspace_id, "role": "member", "may_approve": may_approve}
    with pytest.raises(HTTPException) as refused:
        await grant_team_project(db, current_user=await db.get(User, people["member"]), **link)
    assert refused.value.status_code == 403
    assert (await grant_team_project(db, current_user=await db.get(User, people["owner"]), **link))["id"] == team.id


@pytest.mark.asyncio
async def test_the_webhook_worker_runs_and_counts_its_callback_batch(db):
    factory = async_sessionmaker(db.bind, class_=AsyncSession, expire_on_commit=False)
    sessions: list[AsyncSession] = []

    async def batch(session: AsyncSession) -> int:
        sessions.append(session)
        return 3

    assert await OutboundWebhookWorker(factory, process_callbacks=batch).run_once() == 3
    assert len(sessions) == 1
    state = await db.get(BackgroundWorkerRunState, "outbound_webhook_worker")
    assert (state.status, state.processed_count) == ("success", 3)


@pytest.mark.asyncio
async def test_a_failing_callback_batch_is_recorded_as_a_failed_run(db):
    factory = async_sessionmaker(db.bind, class_=AsyncSession, expire_on_commit=False)

    async def batch(_session: AsyncSession) -> int:
        raise RuntimeError("callback batch failed")

    with pytest.raises(RuntimeError, match="callback batch failed"):
        await OutboundWebhookWorker(factory, process_callbacks=batch).run_once()
    assert (await db.get(BackgroundWorkerRunState, "outbound_webhook_worker")).failure_count == 1


@pytest.mark.asyncio
async def test_callbacks_are_switched_off_only_explicitly_and_never_silently(db, caplog):
    factory = async_sessionmaker(db.bind, class_=AsyncSession, expire_on_commit=False)
    with pytest.raises(TypeError, match="process_callbacks"):
        OutboundWebhookWorker(factory)
    worker = OutboundWebhookWorker(factory, process_callbacks=None)
    assert await worker.run_once() == 0
    with caplog.at_level(logging.WARNING, logger="app.services.outbound_webhook.worker"):
        await worker.start()
        await worker.stop()
    assert "invocation callbacks are not sent" in caplog.text


@contextmanager
def _process_factories_put_back():
    # Building the platform runtime hands its session factory to both process runtimes for the whole process. The one
    # built here uses this test's connection, so the previous factories return before that connection closes.
    with pytest.MonkeyPatch.context() as patch:
        for owner in PROCESS_RUNTIMES:
            patch.setattr(owner, "_async_session_factory", owner._async_session_factory)
        yield


def test_the_previous_process_factories_return_even_after_a_failure(monkeypatch):
    from app import runtime_setup

    previous = [object() for _ in PROCESS_RUNTIMES]
    for owner, factory in zip(PROCESS_RUNTIMES, previous, strict=True):
        monkeypatch.setattr(owner, "_async_session_factory", factory)
    built = async_sessionmaker(class_=AsyncSession)
    with pytest.raises(RuntimeError, match="failed after the build"), _process_factories_put_back():
        runtime_setup.build_platform_runtime(built)
        assert all(owner._async_session_factory is built for owner in PROCESS_RUNTIMES)
        raise RuntimeError("failed after the build")
    assert [owner._async_session_factory for owner in PROCESS_RUNTIMES] == previous


@pytest.mark.asyncio
async def test_the_platform_runtime_wires_the_invocation_callbacks(db, monkeypatch):
    from app import runtime_setup
    from app.services.workspace_integrations.invocations.callbacks import process_invocation_callbacks

    factory = async_sessionmaker(db.bind, class_=AsyncSession, expire_on_commit=False)
    built: list[dict] = []

    class Recorded(OutboundWebhookWorker):
        def __init__(self, factory, **wiring):
            built.append(wiring)
            super().__init__(factory, **wiring)

    monkeypatch.setattr(runtime_setup, "OutboundWebhookWorker", Recorded)
    with _process_factories_put_back():
        runtime_setup.build_platform_runtime(factory)
        assert all(owner._async_session_factory is factory for owner in PROCESS_RUNTIMES)
    assert [wiring.get("process_callbacks") for wiring in built] == [process_invocation_callbacks]
