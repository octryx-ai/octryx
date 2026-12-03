from __future__ import annotations

import asyncio
import json
import time
from datetime import UTC, datetime

import pytest

from tests.support.mail_bridge_support import TOKEN, ScriptedImap, bridge_env, bridge_settings

# isort: split
from mail_bridge import config as bridge_config
from mail_bridge.auth import TokenGate
from mail_bridge.graph_box import GraphBox
from mail_bridge.imap_box import ImapBox, MailboxError
from mail_bridge.items import item
from mail_bridge.push import PushRefusedError
from mail_bridge.watcher import watch_once


def _taken(sent):
    return lambda _config, body: sent.append(body["data"]["title"])


def test_a_malformed_header_is_an_item_and_never_stops_the_watcher(tmp_path):
    config = bridge_settings(tmp_path)
    server = ScriptedImap({1: ("<old@acme.example>", "Already there", "a@acme.example")})
    box = ImapBox(config, opener=lambda _config: server)
    assert watch_once(config, box, send=lambda *_args: None) == 0
    server.mails[2] = ("", "", "")
    server.raw[2] = b"Message-ID: <caf\xe9@acme.example>\r\nSubject: =?utf-8?b?A?=\r\nFrom: b@acme.example\r\n\r\n"
    server.mails[3] = ("<next@acme.example>", "Login broken", "c@acme.example")
    sent: list[str] = []
    assert watch_once(config, box, send=_taken(sent)) == 2
    assert sent[1] == "Login broken"
    broken = box.after(1)[0][1]
    assert broken.message_id.startswith("<caf") and broken.message_id.encode("utf-8")
    json.dumps(item(broken, mailbox="m", organizations={}), ensure_ascii=False).encode("utf-8")


def test_the_arrival_time_is_utc_whatever_the_hosts_zone(tmp_path, monkeypatch):
    monkeypatch.setenv("TZ", "Europe/Zurich")
    time.tzset()
    try:
        server = ScriptedImap({4: ("<z@acme.example>", "Zoned", "a@acme.example")})
        server.arrived[4] = "01-Dec-2026 10:04:00 +0100"
        [(_uid, mail)] = ImapBox(bridge_settings(tmp_path), opener=lambda _config: server).after(3)
        assert mail.received_at == datetime(2026, 12, 1, 9, 4, tzinfo=UTC)
    finally:
        monkeypatch.delenv("TZ")
        time.tzset()


def _graph_box(tmp_path, pages):
    env = bridge_env(tmp_path, MAIL_BRIDGE_PROVIDER="graph", MAIL_BRIDGE_GRAPH_TENANT="t", MAIL_BRIDGE_GRAPH_CLIENT_ID="c")
    secrets = tmp_path / "secrets.json"
    secrets.write_text(json.dumps({**json.loads(secrets.read_text()), "graph_client_secret": "app"}))
    config = bridge_config.load(env)
    hosts: list[str] = []

    def graph(method, url, headers, body):
        hosts.append(url.split("/")[2])
        if url.endswith("/token"):
            return 200, {"access_token": "token-1", "expires_in": 3600}
        return 200, pages(url)

    return config, GraphBox(config, fetcher=graph), hosts


def _message(second: int, subject: str) -> dict:
    return {"internetMessageId": f"<{subject}@acme.example>", "subject": subject,
            "from": {"emailAddress": {"address": "a@acme.example"}},
            "receivedDateTime": f"2026-12-01T09:10:{second:02d}Z"}


def test_graph_mail_in_the_same_second_as_the_mark_is_pushed_once(tmp_path):
    inbox = [_message(5, "first")]
    config, box, _hosts = _graph_box(tmp_path, lambda url: {"value": inbox[-1:] if "desc" in url else inbox})
    sent: list[str] = []
    assert watch_once(config, box, send=_taken(sent)) == 0
    inbox.append(_message(5, "same-second"))
    inbox.append({"subject": "no date"})
    assert watch_once(config, box, send=_taken(sent)) == 1
    assert watch_once(config, box, send=_taken(sent)) == 0
    assert sent == ["same-second"]


def test_graphs_next_link_is_followed_only_on_graph_and_paging_stops_when_enough(tmp_path):
    def pages(url):
        return {"value": [_message(1, "one")], "@odata.nextLink": "https://elsewhere.example/steal"}

    _config, box, hosts = _graph_box(tmp_path, pages)
    assert [mail.subject for mail in box.since(60, 1)] == ["one"]
    with pytest.raises(MailboxError, match="leaves the configured Graph"):
        box.since(60, 5)
    assert "elsewhere.example" not in hosts


def test_a_mail_octryx_refuses_for_good_is_skipped_and_a_passing_fault_is_retried(tmp_path):
    config = bridge_settings(tmp_path)
    server = ScriptedImap({1: ("<old@acme.example>", "Already there", "a@acme.example")})
    box = ImapBox(config, opener=lambda _config: server)
    watch_once(config, box, send=lambda *_args: None)
    server.mails[2] = ("<bad@acme.example>", "Refused", "a@acme.example")
    server.mails[3] = ("<ok@acme.example>", "Taken", "a@acme.example")
    sent: list[str] = []

    def octryx(_config, body):
        if body["data"]["title"] == "Refused":
            raise PushRefusedError(422)
        if not sent:
            sent.append("503")
            raise PushRefusedError(503)
        sent.append(body["data"]["title"])

    assert watch_once(config, box, send=octryx) == 0
    assert watch_once(config, box, send=octryx) == 1
    assert sent == ["503", "Taken"]


def test_the_push_goes_over_https_unless_to_this_host_or_a_named_test_setup(tmp_path):
    with pytest.raises(bridge_config.ConfigError, match="must be https"):
        bridge_settings(tmp_path, MAIL_BRIDGE_OCTRYX_URL="http://octryx.example")
    assert bridge_settings(tmp_path, MAIL_BRIDGE_OCTRYX_URL="http://127.0.0.1:8000").octryx_url
    assert bridge_settings(tmp_path, MAIL_BRIDGE_OCTRYX_URL="http://pod:8000", MAIL_BRIDGE_ALLOW_PLAIN_HTTP="1")


def _call(gate: TokenGate, authorization: str | None) -> tuple[int, bytes, bool]:
    reached: list[bool] = []

    async def app(scope, receive, send):
        reached.append(True)
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"mail"})

    gate._app = app
    answer: list[dict] = []

    async def send(message):
        answer.append(message)

    headers = [(b"authorization", authorization.encode())] if authorization else []
    asyncio.run(gate({"type": "http", "headers": headers}, None, send))
    return answer[0]["status"], answer[1]["body"], bool(reached)


def test_only_a_configured_activation_token_reads_the_mailbox(tmp_path):
    secrets = tmp_path / "secrets.json"
    bridge_settings(tmp_path)
    clock = [0.0]
    gate = TokenGate(None, str(secrets), clock=lambda: clock[0])
    assert _call(gate, f"Bearer {TOKEN}") == (200, b"mail", True)
    for refused in (None, "Bearer " + "u" * 43, f"Basic {TOKEN}"):
        assert _call(gate, refused) == (401, b'{"error": "mcp_token_unknown"}', False)
    rotated = "r" * 43
    secrets.write_text(json.dumps({**json.loads(secrets.read_text()), "mcp_tokens": [rotated]}))
    clock[0] = 6.0
    assert _call(gate, f"Bearer {TOKEN}")[0] == 401
    assert _call(gate, f"Bearer {rotated}")[0] == 200
    secrets.write_text(json.dumps({"install_id": "i"}))
    clock[0] = 12.0
    assert _call(gate, f"Bearer {rotated}")[0] == 401
