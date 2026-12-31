"""What the catalog API reports and allows once an enabled integration is upgraded, withdrawn or broken."""

from __future__ import annotations

from dataclasses import replace

import pytest
from octryx_plugins.integrations import IntegrationCatalog, IntegrationManifest, Setting
from sqlalchemy import select

from app.models import AuditLog, User
from app.services.integration_catalog import registry, store
from app.services.integration_catalog.service import Change, configure_integration
from tests.conftest import shared_test_session_factory
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
from tests.policy_engine_support import bearer

pytestmark = pytest.mark.asyncio

KEY = "acme.style"
MANIFEST = IntegrationManifest(
    key=KEY, name="Style", version="1.0.0", capabilities=("review.check",), permissions=("review.diff.read",),
    settings=(Setting("prefix", "string", "Prefix", ""),))


# What the installation offers, changeable in a test.
class Host:
    def __init__(self) -> None:
        self.manifests, self.condition = [MANIFEST], "ready"

    def catalog(self) -> IntegrationCatalog:
        return IntegrationCatalog(self.manifests)

    def health(self, key: str, settings: dict) -> str:
        if self.condition == "raises":
            raise RuntimeError("provider detail")
        return self.condition

    def validate_settings(self, key: str, settings: dict) -> dict:
        return self.catalog().get(key).configure(settings)


@pytest.fixture
def host(monkeypatch):
    fake = Host()
    for name in ("catalog", "health", "validate_settings"):
        monkeypatch.setattr(registry, name, getattr(fake, name))
    return fake


@pytest.fixture
async def catalog(client, db, host):
    workspace_id = await seed_workspace(db)
    headers = bearer(await seed_member(db, workspace_id=workspace_id, role="owner"))
    await db.commit()
    return Api(client, workspace_id, headers)


class Api:
    def __init__(self, client, workspace_id: str, headers: dict[str, str]) -> None:
        self.client, self.workspace_id, self.headers = client, workspace_id, headers
        self.base = f"/api/v1/workspaces/{workspace_id}/integration-catalog"

    async def read(self) -> dict:
        [item] = (await self.client.get(self.base, headers=self.headers)).json()["items"]
        assert (await self.client.get(f"{self.base}/{KEY}", headers=self.headers)).json() == item
        return item

    async def put(self, revision: int, *, enabled: bool = True, manifest: IntegrationManifest = MANIFEST, **changes):
        consent = {"manifest_digest": manifest.digest, "permissions": list(manifest.permissions)} if enabled else {}
        entry_id = (await self.client.get(f"{self.base}/{KEY}", headers=self.headers)).json()["entry_id"]
        return await self.client.put(f"{self.base}/{KEY}", headers=self.headers, json={
            "enabled": enabled, "expected_id": entry_id, "expected_revision": revision, **consent, **changes})


async def test_an_upgrade_needs_a_new_consent(catalog, host):
    assert (await catalog.put(0, settings={"prefix": "x"})).status_code == 200
    upgraded = replace(MANIFEST, version="1.1.0", permissions=("review.diff.read", "review.file.read"))
    host.manifests = [upgraded]
    item = await catalog.read()
    assert item["state"] == "changed" and item["update_available"] is True
    assert item["configuration"]["version"] == "1.0.0" and item["manifest"]["version"] == "1.1.0"
    assert item["configuration"]["permissions"] == ["review.diff.read"]

    old = await catalog.put(1)
    assert old.status_code == 409 and old.json()["detail"]["code"] == "manifest_changed"
    assert old.json()["detail"]["manifest_digest"] == upgraded.digest
    narrow = await catalog.put(1, manifest=upgraded, permissions=["review.diff.read"])
    assert narrow.status_code == 422
    assert narrow.json()["detail"]["required_permissions"] == ["review.diff.read", "review.file.read"]
    accepted = await catalog.put(1, manifest=upgraded)
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["state"] == "ready" and accepted.json()["update_available"] is False
    assert accepted.json()["configuration"]["settings"] == {"prefix": "x"}


async def test_the_same_version_with_other_content_counts_as_changed(catalog, host):
    await catalog.put(0)
    host.manifests = [replace(MANIFEST, description="Something else")]
    assert (await catalog.read())["state"] == "changed"


async def test_a_withdrawn_integration_can_only_be_disabled_or_removed(catalog, host):
    await catalog.put(0)
    host.manifests = []
    item = await catalog.read()
    assert item["state"] == "missing" and item["manifest"] is None
    assert (await catalog.put(1)).status_code == 404
    assert (await catalog.put(1, enabled=False, settings={"prefix": "x"})).status_code == 404
    disabled = await catalog.put(1, enabled=False)
    assert disabled.status_code == 200 and disabled.json()["state"] == "disabled"
    removed = await catalog.client.delete(f"{catalog.base}/{KEY}", headers=catalog.headers, params={
        "expected_id": disabled.json()["entry_id"], "expected_revision": 2})
    assert removed.status_code == 200
    assert (await catalog.client.get(catalog.base, headers=catalog.headers)).json()["items"] == []


@pytest.mark.parametrize("condition", ["unavailable", "raises"])
async def test_an_unhealthy_integration_is_reported_and_not_enabled(catalog, host, condition):
    host.condition = condition
    refused = await catalog.put(0)
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "integration_unavailable"
    assert "provider detail" not in refused.text
    host.condition = "ready"
    assert (await catalog.put(0)).status_code == 200
    host.condition = condition
    assert (await catalog.read())["state"] == "unhealthy"
    assert (await catalog.put(1, enabled=False)).status_code == 200


async def test_stored_settings_that_no_longer_validate_are_reported(catalog, host, monkeypatch):
    await catalog.put(0)

    def refuse(key, settings):
        raise ValueError("Setting 'prefix' is too short.")

    monkeypatch.setattr(registry, "validate_settings", refuse)
    assert (await catalog.read())["state"] == "invalid_settings"
    refused = await catalog.put(1)
    assert refused.status_code == 422 and refused.json()["detail"]["message"] == "Setting 'prefix' is too short."


async def test_a_credential_is_refused_as_a_setting_and_not_repeated(catalog):
    secret = "ghp_" + "a1B2" * 9
    refused = await catalog.put(0, settings={"prefix": secret})
    assert refused.status_code == 422 and refused.json()["detail"]["code"] == "settings_secret"
    assert refused.json()["detail"]["settings"] == ["prefix"] and secret not in refused.text


async def test_a_disabled_configuration_can_be_prepared_without_consent(catalog):
    prepared = await catalog.put(0, enabled=False, settings={"prefix": "x"})
    assert prepared.status_code == 200, prepared.text
    assert prepared.json()["state"] == "disabled" and prepared.json()["configuration"]["permissions"] == []
    assert prepared.json()["configuration"]["settings"] == {"prefix": "x"}


async def test_losing_a_race_in_the_store_leaves_no_audit_event(catalog, db, monkeypatch):
    async def lost(*args, **kwargs):
        raise store.RevisionConflict(KEY)

    monkeypatch.setattr(store, "save", lost)
    refused = await catalog.put(0)
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "revision_conflict"
    events = (await db.execute(select(AuditLog.action).where(
        AuditLog.project_id == catalog.workspace_id, AuditLog.action.startswith("integration_catalog.")))).all()
    assert events == [] and (await catalog.read())["state"] == "not_configured"


async def test_a_crashing_validator_refuses_the_change_without_its_error_text(catalog, monkeypatch):
    def crash(key, settings):
        raise RuntimeError("provider detail")

    monkeypatch.setattr(registry, "validate_settings", crash)
    refused = await catalog.put(0)
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "integration_unavailable"
    assert "provider detail" not in refused.text


@pytest.mark.committed_db
@pytest.mark.parametrize("meanwhile", ["removed", "changed"])
async def test_the_answer_shows_the_callers_change_whatever_follows_the_commit(db, host, monkeypatch, meanwhile):
    workspace_id = await seed_workspace(db)
    owner_id = await seed_member(db, workspace_id=workspace_id, role="owner")
    await db.commit()

    async def someone_else_acts() -> None:
        async with shared_test_session_factory() as other:
            [row] = await store.entries(other, workspace_id)
            read = {"expected_id": row.id, "expected_revision": 1}
            if meanwhile == "removed":
                await store.remove(other, workspace_id, KEY, **read)
            else:
                await store.save(other, workspace_id, KEY, enabled=False, manifest_digest=MANIFEST.digest,
                                 version="1.0.0", settings={"prefix": "theirs"}, permissions=[], actor_id=owner_id,
                                 capabilities=[], **read)
            await other.commit()

    async with shared_test_session_factory() as session:
        commit = session.commit

        async def commit_then_lose_the_row() -> None:
            await commit()
            await someone_else_acts()

        monkeypatch.setattr(session, "commit", commit_then_lose_the_row)
        change = Change(enabled=False, expected_revision=0, settings={"prefix": "mine"})
        answer = await configure_integration(session, await session.get(User, owner_id), workspace_id, KEY, change)
    assert answer["revision"] == 1 and answer["configuration"]["settings"] == {"prefix": "mine"}
