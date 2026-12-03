"""Named-entity kinds in content handling: where they apply, the masked platform call, and the language settings."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass

import pytest
from sqlalchemy import select

import app.services.content_security.model_call_outcome as model_call_module
import app.services.content_security.model_call_scope as model_call_scope_module
from app.models import AuditLog, UserProject
from app.services.content_detection import ner
from app.services.content_security import ner_settings
from app.services.content_security.handling import SURFACE_GATEWAY, SURFACE_PLATFORM, plan_for
from app.services.content_security.handling_points import POINTS
from app.services.content_security.model_call_scope import ContentHandlingConflictError, ModelCallScope, scope_plan
from app.services.content_security.refusal import ContentPolicyRefusedError
from tests.content_security.model_call_driver_support import DIRECT, DRIVERS, Reply
from tests.factories import make_project
from tests.policy_engine_support import bearer, make_user

NAME = "Anna Keller"


@dataclass
class _Result:
    entity_type: str
    start: int
    end: int


class _Engine:
    def __init__(self) -> None:
        self.threads: list[str] = []

    def analyze(self, text: str, *, language: str, entities: list[str], score_threshold: float) -> list[_Result]:
        self.threads.append(threading.current_thread().name)
        start = text.find(NAME)
        return [_Result("PERSON", start, start + len(NAME))] if start >= 0 and "PERSON" in entities else []


@pytest.fixture
def engine(monkeypatch) -> _Engine:
    fake = _Engine()
    monkeypatch.setattr(ner, "_engine", lambda _lang: fake)
    return fake


def test_named_entity_kinds_act_on_platform_calls_and_never_on_the_coding_agent_gateway():
    settings = {"person_name": "mask", "location": "refuse"}
    platform = plan_for(settings, SURFACE_PLATFORM, None, ("de",))
    gateway = plan_for(settings, SURFACE_GATEWAY, None, ("de",))
    assert platform.action("person_name") == "mask" and platform.ner_languages == ("de",)
    assert gateway.action("person_name") == "none" and gateway.action("location") == "none"


def test_the_gateway_points_and_the_tool_loop_do_not_list_named_entity_kinds():
    listed = {point.id: point.kinds for point in POINTS}
    for point in ("gateway_messages", "gateway_responses", "codex_seat", "tool_results"):
        assert not listed[point] & {"person_name", "location"}, point
    assert {"person_name", "location"} <= listed["model_call"]


@pytest.mark.usefixtures("platform_model_call")
async def test_a_platform_call_masks_the_name_before_the_provider_and_off_the_event_loop(monkeypatch, engine):
    async def plan(_scope, surface):
        return plan_for({"person_name": "mask"}, surface, None, ("de",))

    monkeypatch.setattr(model_call_scope_module, "content_handling_isolated", plan)
    monkeypatch.setattr(model_call_module, "record_decision", lambda _entry: None)
    harness = DRIVERS[DIRECT](monkeypatch, Reply("ok"))
    try:
        await harness.driver.chat(messages=[{"role": "user", "content": f"Write to {NAME} about the invoice."}],
                                  model=harness.model)
    finally:
        await harness.driver.close()
    sent = str(harness.sent())
    assert NAME not in sent and "invoice" in sent
    assert engine.threads and all(name.startswith("content-ner") for name in engine.threads)


class _Broken:
    def __init__(self, reply_only: bool = False) -> None:
        self.reply_only = reply_only

    def analyze(self, text: str, **_kwargs):
        if not self.reply_only or "reply" in text:
            raise RuntimeError("model crashed")
        return []


def _person_plan(monkeypatch, languages: tuple[str, ...] = ("de",)) -> None:
    async def plan(_scope, surface):
        return plan_for({"person_name": "mask"}, surface, None, languages)

    monkeypatch.setattr(model_call_scope_module, "content_handling_isolated", plan)
    monkeypatch.setattr(model_call_module, "record_decision", lambda _entry: None)


@pytest.mark.usefixtures("platform_model_call")
async def test_a_crashing_model_never_lets_the_unread_text_reach_the_provider(monkeypatch):
    _person_plan(monkeypatch)
    monkeypatch.setattr(ner, "_engine", lambda _lang: _Broken())
    harness = DRIVERS[DIRECT](monkeypatch, Reply("ok"))
    try:
        await harness.driver.chat(messages=[{"role": "user", "content": f"Write to {NAME}."}], model=harness.model)
    except ContentPolicyRefusedError as refused:  # refused or withheld: both keep the unread text from the provider
        assert refused.content_notice["policies"] == ["platform:unscanned-content-withheld"]
    finally:
        await harness.driver.close()
    assert NAME not in str(harness.sent())


@pytest.mark.usefixtures("platform_model_call")
async def test_a_crashing_model_on_the_reply_never_releases_it_unread(monkeypatch):
    _person_plan(monkeypatch)
    monkeypatch.setattr(ner, "_engine", lambda _lang: _Broken(reply_only=True))
    harness = DRIVERS[DIRECT](monkeypatch, Reply(f"reply for {NAME}"))
    try:
        released = await harness.driver.chat(messages=[{"role": "user", "content": "Hello"}], model=harness.model)
    except ContentPolicyRefusedError:
        released = None
    finally:
        await harness.driver.close()
    assert NAME not in str(released)


async def test_workspaces_scanning_different_languages_conflict(monkeypatch):
    languages = {"ws-a": ("de",), "ws-b": ("en",)}
    acting = {"ws-a": "mask", "ws-b": "mask"}

    async def plan(workspace_id, surface):
        return plan_for({"person_name": acting[workspace_id]}, surface, None, languages[workspace_id])

    monkeypatch.setattr(model_call_scope_module, "content_handling_isolated", plan)
    with pytest.raises(ContentHandlingConflictError):
        await scope_plan(ModelCallScope(workspace_ids=("ws-a", "ws-b")), SURFACE_PLATFORM)
    acting.update({"ws-a": "none", "ws-b": "none"})
    assert (await scope_plan(ModelCallScope(workspace_ids=("ws-a", "ws-b")), SURFACE_PLATFORM)).ner_languages == (
        "de",)


async def _admin_workspace(db) -> tuple[str, str]:
    workspace = (await make_project(db, name=f"ner-{uuid.uuid4().hex[:6]}", commit=True)).id
    user = await make_user(db, admin=False)
    db.add(UserProject(user_id=user, project_id=workspace, role="admin"))
    await db.commit()
    return workspace, user


def _url(workspace: str, tail: str = "") -> str:
    return f"/api/v1/workspaces/{workspace}/content-handling{tail}"


async def test_without_an_installed_model_no_language_can_be_chosen(client, db, monkeypatch):
    monkeypatch.setattr(ner_settings, "installed_languages", lambda: ())
    workspace, admin = await _admin_workspace(db)
    view = (await client.get(_url(workspace), headers=bearer(admin))).json()
    assert view["ner"] == {"installed": [], "languages": []}
    refused = await client.put(_url(workspace, "/ner-languages"), json={"languages": ["de"]}, headers=bearer(admin))
    assert refused.status_code == 422 and refused.json()["detail"]["code"] == "content_handling_ner_language_unavailable"


async def test_languages_come_first_then_the_kind_acts_and_the_languages_stay_while_it_does(client, db, monkeypatch):
    monkeypatch.setattr(ner_settings, "installed_languages", lambda: ("en", "de"))
    workspace, admin = await _admin_workspace(db)
    early = await client.put(_url(workspace, "/person_name"), json={"action": "mask"}, headers=bearer(admin))
    assert early.status_code == 422 and early.json()["detail"]["code"] == "content_handling_ner_languages_required"

    chosen = await client.put(_url(workspace, "/ner-languages"), json={"languages": ["de", "en", "de"]},
                              headers=bearer(admin))
    assert chosen.json() == {"workspace_id": workspace, "languages": ["de", "en"]}
    assert (await client.put(_url(workspace, "/person_name"), json={"action": "mask"},
                             headers=bearer(admin))).status_code == 200
    cleared = await client.put(_url(workspace, "/ner-languages"), json={"languages": []}, headers=bearer(admin))
    assert cleared.status_code == 409 and cleared.json()["detail"]["kinds"] == ["person_name"]

    view = (await client.get(_url(workspace), headers=bearer(admin))).json()
    assert view["ner"] == {"installed": ["en", "de"], "languages": ["de", "en"]}
    audited = (await db.execute(select(AuditLog.details).where(
        AuditLog.project_id == workspace, AuditLog.resource_id == f"{workspace}:ner_languages"))).scalars().all()
    assert audited == [{"workspace_id": workspace, "kind": "ner_languages", "old": None, "new": "de,en"}]
