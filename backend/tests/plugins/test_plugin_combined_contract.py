"""One plugin package through its whole contract: an event delivered twice, a role changed by the upgrade and a package
whose attachment is refused, while the installed version keeps working."""

from __future__ import annotations

import shutil

import pytest
from sqlalchemy import select

from app.models import PluginInstall, Skill
from app.models.runtime.trigger import TriggerEvent
from app.models.runtime.work_role_model import WorkRole, WorkRoleFunction
from app.services.skill_catalog.lifecycle import published_version
from tests.policy_engine_support import bearer
from tests.support.plugins_support import _in_image, _switch, _workspace_admin
from tests.test_plugin_events import EVENTS, _event, _signed

DUPLICATE = {"event_id": None, "duplicate": True}
ATTACHMENT = "skills/desk-triage/attachments/sample"
SECRET = "AKIA" + "ABCDEFGHIJKLMNOP"
BLOCKED = {"binary": (f"{ATTACHMENT}.bin", b"\xff\xfe\x00\x01"),
           "secret": (f"{ATTACHMENT}.txt", f"key {SECRET}\n".encode())}


def _package(version: str, tools: str, attachment: tuple[str, bytes] | None = None) -> dict[str, dict[str, bytes]]:
    files = {
        "octryx-plugin.yaml": f"""
apiVersion: octryx.ai/plugin/v1
id: acme.desk
name: Desk
version: {version}
publisher: ACME
contributes:
  skills: [skills/desk-triage]
  roles: [roles/desk-agent.yaml]
  triggers:
    - {{type: mail.received, title: A mail arrives, subject_kind: mail, fields: [mailbox, attachments]}}
""".encode(),
        "skills/desk-triage/SKILL.md": b"---\nname: desk-triage\ndescription: Sort incoming mail by urgency. Use it "
                                       b"when a mail arrives.\n---\n\nRead the mail and name its urgency.\n",
        f"{ATTACHMENT}.txt": b"Subject: Printer down\n",
        "roles/desk-agent.yaml": f"""
key: desk_agent
name: Desk agent
description: Reads tickets.
function_keys: [read, desk_triage]
functions:
  - {{key: desk_triage, name: Desk triage, description: Reads tickets., tools: [{tools}]}}
""".encode(),
    }
    if attachment is not None:
        files[attachment[0]] = attachment[1]
    return {"desk": files}


async def _state(db, install_id: str) -> dict:
    install = await db.get(PluginInstall, install_id, populate_existing=True)
    role = (await db.execute(select(WorkRole).where(WorkRole.key == "desk_agent"))).scalar_one()
    function = (await db.execute(select(WorkRoleFunction).where(WorkRoleFunction.key == "desk_triage"))).scalar_one()
    skill = (await db.execute(select(Skill).where(Skill.name == "desk-triage"))).scalar_one()
    published = await published_version(db, skill)
    return {"version": install.version, "status": install.status, "role": (role.id, role.is_active),
            "function": function.id, "tools": list(function.tools_json),
            "skill": (skill.id, published.version if published else None)}


@pytest.mark.asyncio
@pytest.mark.committed_db  # a refused package rolls its own transaction back, never the test's
@pytest.mark.parametrize("blocked", sorted(BLOCKED))
async def test_duplicate_event_changed_role_and_blocked_attachment_hold_together(client, db, tmp_path, blocked):
    user, workspace, _other = await _workspace_admin(db)
    user_id, workspace_id = user.id, workspace.id
    first = await _in_image(db, tmp_path, _package("1.0.0", "get_jira_ticket"))
    assert first["desk"]["outcome"] == "available", first
    assert (await _switch(client, user_id, "acme.desk", workspace_id)).status_code == 200
    install_id = (await db.execute(select(PluginInstall.id).where(
        PluginInstall.plugin_key == "acme.desk", PluginInstall.workspace_id == workspace_id))).scalar_one()
    secret = (await client.post(f"{EVENTS}/{install_id}/secret", headers=bearer(user_id))).json()["event_secret"]

    async def push(event_id: str):
        # The manifest declares "attachments", yet an event carries scalars only: a file never enters the outbox.
        raw, headers = _signed(secret, _event(id=event_id, attachments=[{"content": SECRET}], data={
            "title": "Printer down", "mailbox": "support", "attachments": [{"name": "a.txt", "content": SECRET}]}))
        answer = await client.post(f"{EVENTS}/{install_id}", content=raw, headers=headers)
        assert answer.status_code == 202, answer.text
        return answer.json()

    assert (await push("msg-1"))["duplicate"] is False
    assert await push("msg-1") == DUPLICATE
    before = await _state(db, install_id)
    assert before["tools"] == ["get_jira_ticket"]

    function = await db.get(WorkRoleFunction, before["function"])
    function.tools_json, function.tools_version = ["list_jira_versions"], function.tools_version + 1
    await db.commit()  # edited here: the package's role applies again with the upgrade
    changed = await _in_image(db, tmp_path, _package("1.1.0", "get_jira_ticket, search_jira_tickets"))
    assert changed["desk"]["outcome"] == "upgraded", changed
    after = await _state(db, install_id)
    assert after == {**before, "version": "1.1.0", "tools": ["get_jira_ticket", "search_jira_tickets"]}
    assert await push("msg-1") == DUPLICATE

    refused = await _in_image(db, tmp_path, _package("1.2.0", "list_jira_versions", BLOCKED[blocked]))
    assert refused["desk"]["outcome"] == "failed", refused
    assert refused["desk"]["plugin"] == "acme.desk" and SECRET not in str(refused)
    assert await _state(db, install_id) == after
    assert await push("msg-1") == DUPLICATE
    assert (await push("msg-2"))["duplicate"] is False

    stored = (await db.execute(select(TriggerEvent.dedupe_key, TriggerEvent.data).where(
        TriggerEvent.project_id == workspace_id))).all()
    assert {key.rsplit(":", 1)[1] for key, _ in stored} == {"msg-1", "msg-2"} and len(stored) == 2
    assert all(data == {"title": "Printer down", "mailbox": "support"} for _, data in stored)


@pytest.mark.asyncio
async def test_a_refused_package_keeps_the_installed_plugin_on_and_a_removed_one_switches_it_off(client, db, tmp_path):
    user, workspace, _other = await _workspace_admin(db)
    user_id, workspace_id = user.id, workspace.id
    package = _package("1.0.0", "get_jira_ticket")
    await _in_image(db, tmp_path, package)
    assert (await _switch(client, user_id, "acme.desk", workspace_id)).status_code == 200

    async def statuses() -> set[str]:
        return set((await db.execute(select(PluginInstall.status).where(
            PluginInstall.plugin_key == "acme.desk"))).scalars())

    unreadable = {"desk": {"octryx-plugin.yaml": b"id: [\n"}}  # names no plugin: known by its folder entry
    twice = {**package, "desk-copy": package["desk"]}
    for refused in (unreadable, twice):
        assert (await _in_image(db, tmp_path, refused))["desk"]["outcome"] == "failed"
        assert await statuses() == {"active"}
    for entry in twice:
        shutil.rmtree(tmp_path / entry)
    assert (await _in_image(db, tmp_path, {}))["desk"]["code"] == "missing_from_image"
    assert await statuses() == {"disabled"}
