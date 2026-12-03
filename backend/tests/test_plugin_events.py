from __future__ import annotations

import json
import time

import pytest
from sqlalchemy import select

from app.models import AuditLog, PluginInstall, StoredSecret
from app.services.inbound_alerts.signature import sign_timestamped
from app.services.plugins.events_intake import PluginEventRefusedError, trigger_event
from app.services.plugins.manifest import ManifestError
from app.services.plugins.manifest_parse import parse_manifest
from tests.policy_engine_support import bearer
from tests.support.plugins_support import _in_image, _switch, _workspace_admin

MANIFEST = b"""
apiVersion: octryx.ai/plugin/v1
id: acme.mail
name: Mail
version: 0.1.0
publisher: ACME
contributes:
  triggers:
    - {type: mail.received, title: A mail arrives, subject_kind: mail, fields: [mailbox, sender_domain]}
"""
EVENTS = "/api/v1/plugin-events"


def _manifest(triggers: str) -> str:
    return MANIFEST.decode().split("  triggers:")[0] + f"  triggers: {triggers}\n"


def test_a_plugin_declares_the_events_it_may_push():
    assert parse_manifest(MANIFEST.decode()).as_dict()["contributes"]["triggers"] == [
        {"type": "mail.received", "title": "A mail arrives", "subject_kind": "mail",
         "fields": ["mailbox", "sender_domain"]}]
    for triggers, code in (("[{type: Mail!, subject_kind: mail}]", "manifest_trigger_type_invalid"),
                           ("[{type: mail.received}]", "manifest_trigger_subject_invalid"),
                           ("[{type: a.b, subject_kind: mail, fields: [Bad-Name]}]", "manifest_trigger_fields_invalid"),
                           ("[{type: a.b, subject_kind: mail}, {type: a.b, subject_kind: task}]", "manifest_trigger_duplicate"),
                           ("[{type: a.b, subject_kind: mail, url: x}]", "manifest_unknown_key"),
                           ("[{type: a.b, subject_kind: mail, fields: [previous]}]", "manifest_trigger_field_reserved"),
                           ("[{type: a.b, subject_kind: mail, fields: [raw, truncated]}]",
                            "manifest_trigger_field_reserved")):
        with pytest.raises(ManifestError) as refused:
            parse_manifest(_manifest(triggers))
        assert code in {item["code"] for item in refused.value.issues}, triggers


def _signed(secret: str, body: dict, *, at: int | None = None) -> tuple[bytes, dict[str, str]]:
    raw = json.dumps(body).encode()
    stamp = str(at if at is not None else int(time.time()))
    return raw, {"content-type": "application/json", "x-octryx-timestamp": stamp,
                 "x-octryx-signature": sign_timestamped(secret, stamp, raw)}


def _event(**overrides) -> dict:
    return {"id": "msg-1", "type": "mail.received", "occurred_at": "2026-11-30T08:00:00Z",
            "subject": {"id": "msg-1"}, "data": {"title": "Printer down", "mailbox": "support"}, **overrides}


async def _mail_workspace(client, db, tmp_path):
    user, workspace, _other = await _workspace_admin(db)
    user_id, workspace_id = user.id, workspace.id
    await _in_image(db, tmp_path, {"mail": {"octryx-plugin.yaml": MANIFEST}})
    assert (await _switch(client, user_id, "acme.mail", workspace_id)).status_code == 200
    install = (await db.execute(select(PluginInstall).where(PluginInstall.plugin_key == "acme.mail",
                                                            PluginInstall.workspace_id == workspace_id))).scalar_one()
    return user_id, workspace_id, install.id


@pytest.mark.asyncio
async def test_an_install_takes_events_only_with_its_secret_signed_and_fresh(client, db, tmp_path):
    user_id, _workspace_id, install_id = await _mail_workspace(client, db, tmp_path)
    raw, headers = _signed("not-issued-yet", _event())
    unissued = await client.post(f"{EVENTS}/{install_id}", content=raw, headers=headers)
    assert (unissued.status_code, unissued.json()["detail"]["code"]) == (401, "signature_invalid")

    issued = await client.post(f"{EVENTS}/{install_id}/secret", headers=bearer(user_id))
    assert issued.status_code == 201
    secret = issued.json()["event_secret"]
    assert (await db.execute(select(AuditLog).where(AuditLog.action == "plugin_install.event_secret_issued"))).first()
    for body, headers, code in (
            (*_signed("a-wrong-secret", _event()), "signature_invalid"),
            (*_signed(secret, _event(), at=int(time.time()) - 600), "timestamp_outside_window")):
        refused = await client.post(f"{EVENTS}/{install_id}", content=body, headers=headers)
        assert (refused.status_code, refused.json()["detail"]["code"]) == (401, code)
    unsigned = await client.post(f"{EVENTS}/{install_id}", json=_event())
    assert unsigned.json()["detail"]["code"] == "signature_invalid"
    raw, headers = _signed(secret, _event(type="calendar.changed"))
    unknown = await client.post(f"{EVENTS}/{install_id}", content=raw, headers=headers)
    assert (unknown.status_code, unknown.json()["detail"]["code"]) == (422, "trigger_type_unknown")
    raw, headers = _signed(secret, _event())
    nobody = await client.post(f"{EVENTS}/not-an-install", content=raw, headers=headers)
    # An address that takes no events answers exactly like a wrong signature: nothing tells which installs exist.
    forged = await client.post(f"{EVENTS}/{install_id}", content=raw,
                               headers={**headers, "x-octryx-signature": "sha256=00"})
    assert (nobody.status_code, nobody.json()) == (forged.status_code, forged.json())
    assert forged.json()["detail"]["code"] == "signature_invalid"
    big = await client.post(f"{EVENTS}/{install_id}", content=b"x" * (64 * 1024 + 1), headers=headers)
    assert (big.status_code, big.json()["detail"]["code"]) == (413, "event_too_large")


@pytest.mark.asyncio
async def test_switching_the_plugin_off_drops_its_secret_and_on_again_needs_a_new_one(client, db, tmp_path):
    user_id, workspace_id, install_id = await _mail_workspace(client, db, tmp_path)
    secret = (await client.post(f"{EVENTS}/{install_id}/secret", headers=bearer(user_id))).json()["event_secret"]
    assert (await _switch(client, user_id, "acme.mail", workspace_id, on=False)).status_code == 200
    assert (await db.execute(select(StoredSecret).where(StoredSecret.field_name == install_id))).first() is None
    raw, headers = _signed(secret, _event())
    off = await client.post(f"{EVENTS}/{install_id}", content=raw, headers=headers)
    assert (off.status_code, off.json()["detail"]["code"]) == (401, "signature_invalid")
    assert (await _switch(client, user_id, "acme.mail", workspace_id)).status_code == 200
    again = await client.post(f"{EVENTS}/{install_id}", content=raw, headers=headers)
    assert again.json()["detail"]["code"] == "signature_invalid"


@pytest.mark.asyncio
async def test_only_a_workspace_admin_issues_the_secret_and_never_with_a_key(client, db, tmp_path):
    from app.models import User, UserProject
    from tests.support.plugins_support import uid

    _user_id, workspace_id, install_id = await _mail_workspace(client, db, tmp_path)
    member = User(id=uid(), username=f"m_{uid()[:6]}", email=f"{uid()[:6]}@test.local", password_hash="x",
                  auth_source="local")
    db.add(member)
    await db.flush()
    db.add(UserProject(user_id=member.id, project_id=workspace_id, role="member", granted_by=member.id))
    await db.commit()
    refused = await client.post(f"{EVENTS}/{install_id}/secret", headers=bearer(member.id))
    assert refused.status_code in (403, 404) and "event_secret" not in refused.text
    from app.services.api_key.route_scopes import NO_KEY, required_scope

    assert required_scope("POST", f"{EVENTS}/{install_id}") == NO_KEY


def test_the_event_keeps_item_and_declared_fields_and_takes_its_workspace_and_kind_from_the_install():
    install = PluginInstall(id="install-1", plugin_key="acme.mail", workspace_id="ws-1",
                            manifest_json=parse_manifest(MANIFEST.decode()).as_dict())
    event = trigger_event(install, _event(workspace_id="ws-other", subject={"id": "msg-1", "kind": "run"},
                                          data={"title": "Printer down", "mailbox": "support", "raw": "x",
                                                "nested": {"a": 1}, "body_html": "<p>"}))
    assert (event["workspace_id"], event["type"], event["subject"]) == (
        "ws-1", "plugin:acme.mail:mail.received", {"kind": "mail", "id": "msg-1"})
    assert event["data"] == {"title": "Printer down", "mailbox": "support"}
    assert (event["dedupe_key"], event["external"], event["verified"]) == ("plugin:install-1:msg-1", True, "hmac")
    for broken in (_event(occurred_at="2099-01-01T00:00:00Z"), _event(occurred_at="yesterday"), _event(id=""),
                   _event(subject={}), _event(data=["x"])):
        with pytest.raises(PluginEventRefusedError) as refused:
            trigger_event(install, broken)
        assert refused.value.code == "event_invalid"


@pytest.mark.asyncio
async def test_a_signed_event_lands_once_in_the_outbox_and_its_type_is_bindable_while_the_plugin_is_on(
    client, db, tmp_path,
):
    from app.models.runtime.trigger import TriggerEvent
    from app.services.flows.trigger_catalog import bindable_types

    user_id, workspace_id, install_id = await _mail_workspace(client, db, tmp_path)
    secret = (await client.post(f"{EVENTS}/{install_id}/secret", headers=bearer(user_id))).json()["event_secret"]
    raw, headers = _signed(secret, _event())
    first = await client.post(f"{EVENTS}/{install_id}", content=raw, headers=headers)
    again = await client.post(f"{EVENTS}/{install_id}", content=raw, headers=headers)
    assert first.status_code == 202 and first.json()["duplicate"] is False and first.json()["event_id"]
    assert (again.status_code, again.json()) == (202, {"event_id": None, "duplicate": True})
    row = (await db.execute(select(TriggerEvent).where(TriggerEvent.project_id == workspace_id))).scalar_one()
    assert (row.type, row.source, row.subject_kind, row.subject_id, row.external, row.verified) == (
        "plugin:acme.mail:mail.received", "plugin:acme.mail", "mail", "msg-1", True, "hmac")
    assert row.data == {"title": "Printer down", "mailbox": "support"}

    offered = {item.type: item for item in await bindable_types(db, workspace_id)}
    assert offered["plugin:acme.mail:mail.received"].title == "Mail: A mail arrives"
    assert offered["plugin:acme.mail:mail.received"].external is True
    assert (await _switch(client, user_id, "acme.mail", workspace_id, on=False)).status_code == 200
    assert "plugin:acme.mail:mail.received" not in {item.type for item in await bindable_types(db, workspace_id)}


@pytest.mark.asyncio
async def test_a_new_secret_stops_the_old_one_and_an_api_key_is_never_a_credential_here(client, db, tmp_path, monkeypatch):
    import app.services.api_key.service as api_keys
    from app.models import User
    from app.services.api_key.service import create_api_key_for_user

    user_id, _workspace_id, install_id = await _mail_workspace(client, db, tmp_path)
    old = (await client.post(f"{EVENTS}/{install_id}/secret", headers=bearer(user_id))).json()["event_secret"]
    new = (await client.post(f"{EVENTS}/{install_id}/secret", headers=bearer(user_id))).json()["event_secret"]
    raw, headers = _signed(old, _event())
    stale = await client.post(f"{EVENTS}/{install_id}", content=raw, headers=headers)
    assert (stale.status_code, stale.json()["detail"]["code"]) == (401, "signature_invalid")
    raw, headers = _signed(new, _event(id="msg-2"))
    assert (await client.post(f"{EVENTS}/{install_id}", content=raw, headers=headers)).status_code == 202

    async def permitted(*_args, **_kwargs):
        return True

    monkeypatch.setattr(api_keys, "user_has_permission", permitted)
    _entry, key = await create_api_key_for_user(db, current_user=await db.get(User, user_id), name="ci",
                                                scopes=["admin"], project_id=None, expires_at=None)
    await db.commit()
    with_key = await client.post(f"{EVENTS}/{install_id}/secret", headers={"X-API-Key": key})
    assert with_key.status_code == 403 and "event_secret" not in with_key.text


@pytest.mark.asyncio
async def test_a_body_with_nan_or_a_timestamp_in_other_digits_is_refused(client, db, tmp_path):
    user_id, _workspace_id, install_id = await _mail_workspace(client, db, tmp_path)
    secret = (await client.post(f"{EVENTS}/{install_id}/secret", headers=bearer(user_id))).json()["event_secret"]
    stamp = str(int(time.time()))
    raw = b'{"id": "m", "type": "mail.received", "occurred_at": "2026-11-30T08:00:00Z", "subject": {"id": "m"}, ' \
          b'"data": {"title": NaN}}'
    headers = {"x-octryx-timestamp": stamp, "x-octryx-signature": sign_timestamped(secret, stamp, raw)}
    nan = await client.post(f"{EVENTS}/{install_id}", content=raw, headers=headers)
    assert (nan.status_code, nan.json()["detail"]["code"]) == (422, "event_invalid")
    # "\u00b2" (superscript two) is a digit to str.isdigit() but not to int(): it must be refused, never crash.
    odd_stamp = stamp[:-1] + "\u00b2"
    body, _ = _signed(secret, _event())
    odd = await client.post(f"{EVENTS}/{install_id}", content=body, headers=[
        ("x-octryx-timestamp", odd_stamp.encode("latin-1")),
        ("x-octryx-signature", sign_timestamped(secret, odd_stamp, body).encode())])
    assert (odd.status_code, odd.json()["detail"]["code"]) == (401, "signature_invalid")
