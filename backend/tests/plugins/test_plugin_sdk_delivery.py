"""A publisher can prepare the exact request consumed by the installed plugin route."""

import json

import pytest
import yaml
from octryx_plugins import event_headers, parse_manifest, validate_event

from tests.test_plugin_event_versions import _secret
from tests.test_plugin_events import EVENTS, MANIFEST, _event, _mail_workspace


@pytest.mark.asyncio
async def test_signed_sdk_event_is_accepted_once_and_changes_are_refused(client, db, tmp_path):
    owner, _, installation = await _mail_workspace(client, db, tmp_path)
    url = f"{EVENTS}/{installation}"
    secret = await _secret(client, owner, installation)
    manifest = parse_manifest(yaml.safe_load(MANIFEST))
    event = _event(id="delivery-1", data={"title": "Überprüfung"})
    assert validate_event(manifest.triggers, event).id == event["id"]
    raw = json.dumps(event, ensure_ascii=False).encode()
    headers = event_headers(raw, secret=secret)
    changed = await client.post(url, content=raw + b" ", headers=headers)
    assert changed.status_code == 401 and changed.json()["detail"]["code"] == "signature_invalid"
    first = await client.post(url, content=raw, headers=headers)
    assert first.json()["event_id"] and first.json()["duplicate"] is False
    again = await client.post(url, content=raw, headers=event_headers(raw, secret=secret))
    assert again.json() == {"event_id": None, "duplicate": True}
    await _secret(client, owner, installation)
    assert (await client.post(url, content=raw, headers=headers)).status_code == 401
