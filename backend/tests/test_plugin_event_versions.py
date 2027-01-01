"""Plugin event schema versions: kept on the stored event, refused when the installed plugin does not take them, and one
event id counts once across an upgrade and a rollback of the plugin."""

from __future__ import annotations

import pytest
from octryx_plugins import ManifestError
from octryx_plugins.events_version import VERSION_KEY, stored_version
from sqlalchemy import select, update

from app.models import PluginInstall
from app.models.runtime.trigger import TriggerEvent
from app.services.plugins import events_intake
from app.services.plugins.events_intake import PluginEventRefusedError, trigger_event
from app.services.plugins.events_secret import issue_secret, sync_event_secret
from app.services.plugins.manifest_parse import parse_manifest
from tests.policy_engine_support import bearer
from tests.support.plugins_support import _in_image, _switch
from tests.test_plugin_events import EVENTS, MANIFEST, _event, _mail_workspace, _manifest, _signed

DUPLICATE = {"event_id": None, "duplicate": True}
_FIELDS = b"fields: [mailbox, sender_domain]"


def _package(version: str, declared: str = "") -> dict[str, dict[str, bytes]]:
    manifest = MANIFEST.replace(b"version: 0.1.0", f"version: {version}".encode())
    return {"mail": {"octryx-plugin.yaml": manifest.replace(_FIELDS, _FIELDS + declared.encode())}}


async def _upgrade(db, folder, package) -> None:
    assert (await _in_image(db, folder, package))["mail"]["outcome"] == "upgraded"


async def _secret(client, user_id: str, install_id: str) -> str:
    return (await client.post(f"{EVENTS}/{install_id}/secret", headers=bearer(user_id))).json()["event_secret"]


async def _push(client, install_id: str, secret: str, **event):
    raw, headers = _signed(secret, _event(**event))
    return await client.post(f"{EVENTS}/{install_id}", content=raw, headers=headers)


async def _stored(db, workspace_id: str) -> dict[str, int]:
    rows = (await db.execute(select(TriggerEvent.dedupe_key, TriggerEvent.data).where(
        TriggerEvent.project_id == workspace_id))).all()
    return {key.rsplit(":", 1)[1]: stored_version(data) for key, data in rows}


def _refused(answer, status: int, code: str) -> bool:
    return (answer.status_code, answer.json()["detail"]["code"]) == (status, code)


def _install(declared: str = "") -> PluginInstall:
    manifest = _package("0.1.0", declared)["mail"]["octryx-plugin.yaml"].decode()
    return PluginInstall(id="install-1", plugin_key="acme.mail", workspace_id="ws-1",
                         manifest_json=parse_manifest(manifest).as_dict())


def test_a_manifest_declares_the_schema_versions_it_takes_and_one_without_them_reads_as_before():
    [plain] = _install().manifest_json["contributes"]["triggers"]
    assert set(plain) == {"type", "title", "subject_kind", "fields"}
    [versioned] = _install(", schema_version: 3, accepts: [2, 1, 2, 3]").manifest_json["contributes"]["triggers"]
    assert (versioned["schema_version"], versioned["accepts"]) == (3, [1, 2])
    for declared in ("schema_version: 0", "schema_version: true", "schema_version: '2'", "schema_version: 1001",
                     "schema_version: null", "accepts: 1", "accepts: [x]", "accepts: [0]",
                     "accepts: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]"):
        with pytest.raises(ManifestError) as refused:
            parse_manifest(_manifest(f"[{{type: a.b, subject_kind: mail, {declared}}}]"))
        assert "manifest_trigger_version_invalid" in {item["code"] for item in refused.value.issues}, declared


def test_an_event_without_a_version_is_version_1_and_the_dedupe_key_never_names_a_version():
    install = _install(", schema_version: 2, accepts: [1]")
    first, second = trigger_event(install, _event()), trigger_event(install, _event(schema_version=2))
    assert first["dedupe_key"] == second["dedupe_key"] == "plugin:install-1:msg-1"
    assert VERSION_KEY not in first["data"] and stored_version(first["data"]) == 1
    assert second["data"] == {**first["data"], VERSION_KEY: 2}
    assert trigger_event(install, _event(schema_version=2, data=None))["data"] == {VERSION_KEY: 2}
    # The sender cannot write the marker itself.
    assert VERSION_KEY not in trigger_event(install, _event(data={VERSION_KEY: 9}))["data"]


def test_a_version_that_is_malformed_or_not_taken_is_refused_by_name():
    for value in (None, True, "2", 1.0, 0, -1, 1001, [1]):
        with pytest.raises(PluginEventRefusedError) as refused:
            trigger_event(_install(), _event(schema_version=value))
        assert (refused.value.status, refused.value.code) == (422, "event_invalid"), value
    for declared, sent in (("", 2), (", schema_version: 2", 1), (", schema_version: 2, accepts: [1]", 3)):
        with pytest.raises(PluginEventRefusedError) as refused:
            trigger_event(_install(declared), _event(schema_version=sent))
        assert (refused.value.status, refused.value.code) == (422, "schema_version_unsupported"), declared
    with pytest.raises(PluginEventRefusedError) as unversioned:
        trigger_event(_install(", schema_version: 2"), _event())
    assert unversioned.value.code == "schema_version_unsupported"


@pytest.mark.asyncio
async def test_events_count_once_and_incompatible_ones_are_refused_across_upgrade_and_rollback(client, db, tmp_path):
    user_id, workspace_id, install_id = await _mail_workspace(client, db, tmp_path)
    secret = await _secret(client, user_id, install_id)
    assert (await _push(client, install_id, secret, id="old")).json()["duplicate"] is False
    assert (await _push(client, install_id, secret, id="old", schema_version=1)).json() == DUPLICATE
    assert _refused(await _push(client, install_id, secret, id="new", schema_version=2), 422,
                    "schema_version_unsupported")

    await _upgrade(db, tmp_path, _package("0.2.0", ", schema_version: 2, accepts: [1]"))
    assert (await _push(client, install_id, secret, id="old")).json() == DUPLICATE
    assert (await _push(client, install_id, secret, id="old", schema_version=2)).json() == DUPLICATE
    assert (await _push(client, install_id, secret, id="new", schema_version=2)).json()["duplicate"] is False
    assert (await _push(client, install_id, secret, id="late")).json()["duplicate"] is False

    await _upgrade(db, tmp_path, _package("0.3.0", ", schema_version: 2"))
    # A retry of what was taken before the upgrade is answered as one; a new event in the old schema is refused.
    assert (await _push(client, install_id, secret, id="late")).json() == DUPLICATE
    assert _refused(await _push(client, install_id, secret, id="too-late"), 422, "schema_version_unsupported")

    await _upgrade(db, tmp_path, _package("0.1.0"))
    assert (await _push(client, install_id, secret, id="new", schema_version=2)).json() == DUPLICATE
    # Not a retry: this id was taken in another schema version.
    for event_id in ("old", "back"):
        assert _refused(await _push(client, install_id, secret, id=event_id, schema_version=2), 422,
                        "schema_version_unsupported")
    assert (await _push(client, install_id, secret, id="back")).json()["duplicate"] is False
    assert await _stored(db, workspace_id) == {"old": 1, "new": 2, "late": 1, "back": 1}


@pytest.mark.asyncio
async def test_a_retry_of_a_type_the_upgrade_dropped_is_a_duplicate_and_a_new_event_of_it_is_refused(
    client, db, tmp_path,
):
    user_id, workspace_id, install_id = await _mail_workspace(client, db, tmp_path)
    secret = await _secret(client, user_id, install_id)
    assert (await _push(client, install_id, secret)).status_code == 202
    renamed = _package("0.2.0")["mail"]["octryx-plugin.yaml"].replace(b"mail.received", b"mail.arrived")
    await _upgrade(db, tmp_path, {"mail": {"octryx-plugin.yaml": renamed}})
    assert (await _push(client, install_id, secret)).json() == DUPLICATE
    for event in ({"id": "msg-2"}, {"type": "mail.never"}, {"id": ""}, {"schema_version": "x"}):
        assert _refused(await _push(client, install_id, secret, **event), 422, "trigger_type_unknown"), event
    assert await _stored(db, workspace_id) == {"msg-1": 1}


@pytest.mark.asyncio
@pytest.mark.committed_db
async def test_a_switched_off_plugin_hears_nothing_about_versions_or_events_it_sent_before(client, db, tmp_path):
    user_id, workspace_id, install_id = await _mail_workspace(client, db, tmp_path)
    secret = await _secret(client, user_id, install_id)
    assert (await _push(client, install_id, secret)).status_code == 202
    assert (await _switch(client, user_id, "acme.mail", workspace_id, on=False)).status_code == 200
    await _upgrade(db, tmp_path, _package("0.2.0", ", schema_version: 2"))
    current = await db.get(PluginInstall, install_id, populate_existing=True)
    assert current.version == "0.2.0"
    assert current.manifest_json["contributes"]["triggers"][0].get("schema_version") == 2
    await db.commit()
    events = ({}, {"id": "msg-2"}, {"id": "msg-2", "schema_version": 2}, {"schema_version": 9})
    for event in events:
        assert _refused(await _push(client, install_id, secret, **event), 401, "signature_invalid"), event
    assert (await _switch(client, user_id, "acme.mail", workspace_id)).status_code == 200
    for event in events:  # on again: the revoked secret stays revoked
        assert _refused(await _push(client, install_id, secret, **event), 401, "signature_invalid"), event
    fresh = await _secret(client, user_id, install_id)
    accepted = await _push(client, install_id, fresh, id="msg-2", schema_version=2)
    assert accepted.status_code == 202, accepted.text
    assert accepted.json()["duplicate"] is False
    assert await _stored(db, workspace_id) == {"msg-1": 1, "msg-2": 2}


@pytest.mark.asyncio
@pytest.mark.parametrize("revoked", ["install", "secret", "rotation", "replacement"])
async def test_access_revoked_while_an_event_is_checked_stores_nothing(client, db, tmp_path, monkeypatch, revoked):
    user_id, workspace_id, install_id = await _mail_workspace(client, db, tmp_path)
    secret = await _secret(client, user_id, install_id)
    read_secret = events_intake.install_secret

    async def revoked_after_the_read(session, install):
        value = await read_secret(session, install)
        if revoked == "install":  # behind the loaded row's back, as another transaction would
            await session.execute(update(PluginInstall).where(PluginInstall.id == install_id).values(
                status="disabled").execution_options(synchronize_session=False))
        elif revoked == "rotation":
            await issue_secret(session, install)
        else:
            await sync_event_secret(session, install, False)
            await session.flush()
            if revoked == "replacement":
                await issue_secret(session, install)
        return value

    monkeypatch.setattr(events_intake, "install_secret", revoked_after_the_read)
    assert _refused(await _push(client, install_id, secret), 401, "signature_invalid")
    assert await _stored(db, workspace_id) == {}
