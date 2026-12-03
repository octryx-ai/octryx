from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from tests.support.mail_bridge_support import BRIDGE, NOW, ORGS, ScriptedImap, bridge_settings

# isort: split
from mail_bridge import config as bridge_config
from mail_bridge.imap_box import ImapBox
from mail_bridge.items import Mail, item, mail_id
from mail_bridge.push import PushRefusedError, event
from mail_bridge.server import build, list_items
from mail_bridge.watcher import watch_once


def _config(tmp_path: Path, **env) -> bridge_config.Config:
    return bridge_settings(tmp_path, **env)


def test_a_mail_is_an_item_of_its_senders_organization_never_its_person(tmp_path):
    mail = Mail("<a1@acme.example>", "Printer on floor 3 is down", '"Erika Muster" <erika.muster@eu.acme.example>', NOW)
    found = item(mail, mailbox="support@octryx.test", organizations=ORGS)
    assert found == {"id": mail_id("<a1@acme.example>"), "title": "Printer on floor 3 is down", "kind": "mail",
                     "status": "received", "assignee": None, "customer": "ACME Retail",
                     "created_at": NOW.isoformat(), "updated_at": NOW.isoformat(), "link": None, "external": True}
    assert "Erika" not in json.dumps(found) and "muster" not in json.dumps(found)
    unknown = item(Mail("<b@x>", "", "someone@other.example", NOW), mailbox="m", organizations=ORGS)
    assert (unknown["customer"], unknown["title"]) == ("other.example", "(no subject)")


def test_the_imap_mailbox_reads_headers_read_only_after_a_mark(tmp_path):
    server = ScriptedImap({4: ("<m4@acme.example>", "=?utf-8?q?Price_=E2=82=AC10?=", "a@acme.example"),
                           5: ("<m5@acme.example>", "Invoice question", "b@acme.example")})
    box = ImapBox(_config(tmp_path), opener=lambda _config: server)
    assert box.newest_uid() == 5
    [(uid, mail)] = box.after(4)
    assert (uid, mail.message_id, mail.subject) == (5, "<m5@acme.example>", "Invoice question")
    assert box.after(5) == []
    assert ("select", '"INBOX"', True) in server.calls
    assert box.after(3)[0][1].subject == "Price €10"


def test_the_watcher_starts_from_what_is_there_and_pushes_each_new_mail_once(tmp_path):
    config = _config(tmp_path)
    server = ScriptedImap({1: ("<old@acme.example>", "Already there", "a@acme.example")})
    box = ImapBox(config, opener=lambda _config: server)
    sent: list[dict] = []
    assert watch_once(config, box, send=lambda _config, body: sent.append(body)) == 0
    server.mails[2] = ("<new@acme.example>", "Login broken", "c@acme.example")
    server.mails[3] = ("<next@acme.example>", "Still broken", "c@acme.example")

    def refuse_second(_config, body):
        if len(sent) == 1:
            raise PushRefusedError(503)
        sent.append(body)

    assert watch_once(config, box, send=refuse_second) == 1
    assert watch_once(config, box, send=lambda _config, body: sent.append(body)) == 1
    assert watch_once(config, box, send=lambda _config, body: sent.append(body)) == 0
    assert [body["data"]["title"] for body in sent] == ["Login broken", "Still broken"]
    assert sent[0] == {"id": mail_id("<new@acme.example>"), "type": "mail.received", "occurred_at": sent[0]["occurred_at"],
                       "subject": {"id": mail_id("<new@acme.example>")}, "data": {
                           "title": "Login broken", "kind": "mail", "status": "received", "customer": "ACME Retail",
                           "created_at": sent[0]["occurred_at"], "mailbox": "support@octryx.test",
                           "sender_domain": "acme.example"}}


def test_the_mark_is_taken_before_the_event_secret_exists_so_later_mail_is_pushed_once_it_does(tmp_path):
    from mail_bridge.watcher import baseline

    config = _config(tmp_path)
    waiting = bridge_config.Config(**{**{name: getattr(config, name) for name in config.__slots__},
                                      "install_id": "", "event_secret": ""})
    server = ScriptedImap({1: ("<old@acme.example>", "Already there", "a@acme.example")})
    box = ImapBox(config, opener=lambda _config: server)
    assert baseline(waiting, box) is True
    server.mails[2] = ("<new@acme.example>", "Arrived before the secret", "a@acme.example")
    sent: list[dict] = []
    assert watch_once(config, box, send=lambda _config, body: sent.append(body)) == 1
    assert [body["data"]["title"] for body in sent] == ["Arrived before the secret"]


def test_a_recreated_mailbox_starts_again_from_what_it_holds_never_from_an_old_number(tmp_path):
    config = _config(tmp_path)
    server = ScriptedImap({number: (f"<o{number}@acme.example>", f"Old {number}", "a@acme.example")
                           for number in range(1, 6)})
    box = ImapBox(config, opener=lambda _config: server)
    assert watch_once(config, box, send=lambda *_args: None) == 0
    server.mails, server.uid_validity = {1: ("<n1@acme.example>", "Already in the new box", "a@acme.example")}, b"8"
    sent: list[dict] = []
    assert watch_once(config, box, send=lambda _config, body: sent.append(body)) == 0
    server.mails[2] = ("<n2@acme.example>", "New mail", "a@acme.example")
    assert watch_once(config, box, send=lambda _config, body: sent.append(body)) == 1
    assert [body["data"]["title"] for body in sent] == ["New mail"]


def test_the_bridge_answers_the_source_contract_through_mcp(tmp_path):
    from mcp.shared.memory import create_connected_server_and_client_session

    from app.services.workflow_runs.sources.contract import normalized_item
    from app.services.workflow_runs.sources.plugin import _answer

    class Recent:
        def since(self, minutes, limit):
            return [Mail("<r1@acme.example>", "Refund request", "x@acme.example", NOW),
                    Mail("<r2@acme.example>", "Login broken", "y@acme.example", NOW - timedelta(minutes=5))][:limit]

    config = _config(tmp_path)
    assert [entry["title"] for entry in list_items(config, Recent(), "inbox", {"text": "login"})["items"]] == [
        "Login broken"]
    assert list_items(config, Recent(), "other", {})["items"] == []

    async def call():
        server = build(config, Recent(), hosts=["mail-bridge.internal:8443"])
        async with create_connected_server_and_client_session(server._mcp_server) as client:
            tools = [tool.name for tool in (await client.list_tools()).tools]
            answered = await client.call_tool("source_list_items", {"source": "inbox", "query": {"since": "-24h"}})
        return tools, answered.model_dump()

    import asyncio

    tools, answered = asyncio.run(call())
    assert tools == ["source_list_items"]
    items = [normalized_item(raw) for raw in _answer(answered)["items"]]
    assert [(entry["title"], entry["customer"], entry["external"]) for entry in items] == [
        ("Refund request", "ACME Retail", True), ("Login broken", "ACME Retail", True)]


def test_a_bridge_without_its_secrets_does_not_start(tmp_path):
    with pytest.raises(bridge_config.ConfigError, match="secret file"):
        bridge_config.load({"MAIL_BRIDGE_SECRETS": str(tmp_path / "missing.json")})
    secrets = tmp_path / "secrets.json"
    secrets.write_text(json.dumps({"install_id": "i"}))
    with pytest.raises(bridge_config.ConfigError, match="imap_password"):
        bridge_config.load({"MAIL_BRIDGE_SECRETS": str(secrets), "MAIL_BRIDGE_MAILBOX": "m",
                            "MAIL_BRIDGE_OCTRYX_URL": "https://o", "MAIL_BRIDGE_IMAP_HOST": "h",
                            "MAIL_BRIDGE_IMAP_USER": "u"})
    assert event({"id": "mail-1", "title": "t", "created_at": NOW.isoformat()}, mailbox="m", sender="")[
        "data"]["sender_domain"] is None


@pytest.mark.asyncio
async def test_the_bridges_signed_push_is_the_plugins_trigger_event_in_octryx(client, db, tmp_path):
    from mail_bridge.push import push
    from sqlalchemy import select

    from app.models import PluginInstall, TriggerEvent
    from tests.policy_engine_support import bearer
    from tests.support.plugins_support import _in_image, _switch, _workspace_admin

    manifest = (BRIDGE.parent / "octryx-plugin.yaml").read_bytes()
    user, workspace, _other = await _workspace_admin(db)
    user_id, workspace_id = user.id, workspace.id
    await _in_image(db, tmp_path / "image", {"mail-inbox": {"octryx-plugin.yaml": manifest}})
    assert (await _switch(client, user_id, "octryx.mail-inbox", workspace_id)).status_code == 200
    install = (await db.execute(select(PluginInstall).where(PluginInstall.plugin_key == "octryx.mail-inbox",
                                                            PluginInstall.workspace_id == workspace_id))).scalar_one()
    issued = (await client.post(f"/api/v1/plugin-events/{install.id}/secret", headers=bearer(user_id))).json()
    secrets = tmp_path / "secrets.json"
    secrets.write_text(json.dumps({"install_id": install.id, "event_secret": issued["event_secret"],
                                   "imap_password": "pw"}))
    config = bridge_config.load({
        "MAIL_BRIDGE_SECRETS": str(secrets), "MAIL_BRIDGE_MAILBOX": "support@octryx.test",
        "MAIL_BRIDGE_OCTRYX_URL": "https://octryx.test", "MAIL_BRIDGE_IMAP_HOST": "imap.test",
        "MAIL_BRIDGE_IMAP_USER": "support", "MAIL_BRIDGE_ORGANIZATIONS": json.dumps(ORGS)})
    mail = Mail("<p1@acme.example>", "Printer on floor 3 is down", "erika@acme.example", datetime.now(UTC))
    requests = []
    push(config, event(item(mail, mailbox=config.mailbox, organizations=ORGS), mailbox=config.mailbox,
                       sender=mail.sender), send=lambda request: requests.append(request) or 202)
    [request] = requests
    path = request.full_url.removeprefix("https://octryx.test")
    answered = await client.post(path, content=request.data, headers=dict(request.header_items()))
    assert answered.status_code == 202, answered.text
    replayed = await client.post(path, content=request.data, headers=dict(request.header_items()))
    assert replayed.json()["duplicate"] is True
    [stored] = (await db.execute(select(TriggerEvent).where(TriggerEvent.project_id == workspace_id))).scalars().all()
    assert (stored.type, stored.subject_kind, stored.external, stored.verified) == (
        "plugin:octryx.mail-inbox:mail.received", "mail", True, "hmac")
    assert (stored.data["title"], stored.data["customer"], stored.data["sender_domain"]) == (
        "Printer on floor 3 is down", "ACME Retail", "acme.example")
    assert "erika" not in json.dumps(stored.data)


def test_the_graph_mailbox_reads_by_arrival_with_one_cached_app_token(tmp_path):
    from mail_bridge.graph_box import GraphBox
    from mail_bridge.imap_box import MailboxError

    secrets = tmp_path / "graph.json"
    secrets.write_text(json.dumps({"install_id": "i", "event_secret": "e", "graph_client_secret": "app-secret"}))
    config = bridge_config.load({
        "MAIL_BRIDGE_SECRETS": str(secrets), "MAIL_BRIDGE_PROVIDER": "graph", "MAIL_BRIDGE_MAILBOX": "support@acme.test",
        "MAIL_BRIDGE_OCTRYX_URL": "https://octryx.test", "MAIL_BRIDGE_GRAPH_TENANT": "tenant-1",
        "MAIL_BRIDGE_GRAPH_CLIENT_ID": "app-1", "MAIL_BRIDGE_STATE": str(tmp_path / "state.json")})

    def message(minute: int, subject: str) -> dict:
        return {"internetMessageId": f"<g{minute}@acme.example>", "subject": subject,
                "from": {"emailAddress": {"name": "Erika Muster", "address": "erika@acme.example"}},
                "receivedDateTime": f"2026-12-01T09:{minute:02d}:00Z"}

    calls: list[tuple[str, str]] = []

    def graph(method, url, headers, body):
        calls.append((method, url))
        if url.endswith("/oauth2/v2.0/token"):
            assert b"client_secret=app-secret" in body and b"grant_type=client_credentials" in body
            return 200, {"access_token": "token-1", "expires_in": 3600}
        assert headers["Authorization"] == "Bearer token-1"
        if "skiptoken" in url:
            return 200, {"value": [message(12, "Second page")]}
        assert "/users/support%40acme.test/mailFolders/inbox/messages?" in url
        if "desc" in url:
            return 200, {"value": [message(12, "Second page")]}
        return 200, {"value": [message(10, "Order 1"), message(11, "Order 2")],
                     "@odata.nextLink": "https://graph.microsoft.com/v1.0/users/next?$skiptoken=2"}

    box = GraphBox(config, fetcher=graph)
    newest = box.newest_uid()
    assert newest == int(datetime(2026, 12, 1, 9, 12, tzinfo=UTC).timestamp() * 1000)
    mark = int(datetime(2026, 12, 1, 9, 10, tzinfo=UTC).timestamp() * 1000)
    assert [mail.subject for _uid, mail in box.after(mark)] == ["Order 1", "Order 2", "Second page"]
    assert [method for method, url in calls if url.endswith("/token")] == ["POST"]
    assert "Erika" not in json.dumps(item(box.after(0)[0][1], mailbox="m", organizations={}))

    refused = GraphBox(config, fetcher=lambda *_args: (401, {}))
    with pytest.raises(MailboxError, match="token endpoint answered 401"):
        refused.newest_uid()
