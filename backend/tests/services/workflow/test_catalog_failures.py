"""Broken or non-review integrations: each affects only itself, and no private error text leaves the host."""

from __future__ import annotations

from dataclasses import replace

import pytest
from octryx_plugins.integrations import IntegrationManifest, Setting

from app.services.integration_catalog import registry
from app.services.integration_catalog.registry import IntegrationProvider
from app.services.integration_catalog.review import with_integrations
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
from tests.policy_engine_support import bearer
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.services.workflow.test_catalog_review import _enable, _pause
from tests.services.workflow.test_review_sdk_checks import RoundCheck, _due, _reviewed

pytestmark = pytest.mark.usefixtures("scripted_pool")
PRIVATE = "private detail"
KEY, CONFLICTS = "example.reports", "octryx.conflict-markers"
REPORTS = IntegrationManifest(KEY, "Reports", "1.0.0", ("report.export",), ("report.write",),
                              (Setting("limit", "integer", "Limit", 5),))
REVIEWS = replace(REPORTS, capabilities=("review.check",), permissions=("review.diff.read",))


class Host:
    def __init__(self):
        self.error, self.ready = None, True

    def check_settings(self, settings):
        if self.error is not None:
            raise self.error

    def is_ready(self, settings):
        if isinstance(self.ready, Exception):
            raise self.ready
        return self.ready

    def install(self, manifest=REPORTS):
        build = (lambda settings: RoundCheck(KEY)) if "review.check" in manifest.capabilities else None
        registry.install_integrations([IntegrationProvider(manifest, build, self.check_settings, self.is_ready)])


@pytest.fixture
def host():
    found = Host()
    found.install()
    yield found
    registry.install_integrations(())


@pytest.mark.parametrize("state", ["ready", "changed", "missing", "invalid", "validator", "unhealthy"])
async def test_an_integration_that_does_not_review_never_affects_a_review(db, tmp_path, host, state):
    run, _session, _root = await _due(db, tmp_path)
    await _enable(db, run, KEY, **({"settings": {"limit": "many"}} if state == "invalid" else {}))
    if state == "changed":
        host.install(replace(REPORTS, version="1.1.0"))
    elif state == "missing":
        registry.install_integrations(())
    elif state == "validator":
        host.error = OSError(PRIVATE)
    host.ready = state != "unhealthy"
    await _reviewed(db, run, with_integrations(None))
    assert (run.status, run.context["review"]["verdict"]) == ("completed", "pass")
    assert "review_checks" not in run.context["review"]


@pytest.mark.parametrize(("state", "reason"), [
    ("withdrawn", "not the one that was approved"), ("validator", "not available"), ("unhealthy", "not available"),
    ("builder", "not available"),
])
async def test_a_review_integration_that_stopped_working_blocks_with_its_name(
        db, tmp_path, host, monkeypatch, state, reason):
    host.install(REVIEWS)
    run, _session, _root = await _due(db, tmp_path)
    await _enable(db, run, KEY)
    if state == "withdrawn":
        host.install()
    elif state == "validator":
        host.error = OSError(PRIVATE)
    elif state == "builder":  # it fails between the health check and the review
        def broken(settings):
            raise OSError(PRIVATE)

        registry.install_integrations([IntegrationProvider(REVIEWS, broken)])
        monkeypatch.setattr(registry, "health", lambda key, settings: "ready")
    host.ready = state != "unhealthy"
    await _reviewed(db, run, with_integrations(None))
    message = _pause(run)
    assert KEY in message and reason in message and PRIVATE not in message


@pytest.fixture
async def api(client, db, host):
    workspace_id = await seed_workspace(db)
    headers = bearer(await seed_member(db, workspace_id=workspace_id, role="owner"))
    await db.commit()
    url = f"/api/v1/workspaces/{workspace_id}/integration-catalog"

    async def states():
        answer = await client.get(url, headers=headers)
        assert answer.status_code == 200 and PRIVATE not in answer.text, answer.text
        return {item["key"]: item["state"] for item in answer.json()["items"]}

    async def enable():
        return await client.put(f"{url}/{KEY}", headers=headers, json={
            "enabled": True, "expected_revision": 0, "manifest_digest": REPORTS.digest,
            "permissions": list(REPORTS.permissions)})

    return states, enable


@pytest.mark.parametrize("error", [OSError(PRIVATE), KeyError(PRIVATE)])
async def test_a_crashing_validator_is_unavailable_and_hides_no_other_integration(api, host, caplog, error):
    states, enable = api
    host.error = error
    refused = await enable()
    assert (refused.status_code, refused.json()["detail"]["code"]) == (409, "integration_unavailable")
    host.error = None
    assert (await enable()).status_code == 200
    host.error = error
    found = await states()
    assert (found[KEY], found[CONFLICTS]) == ("unhealthy", "not_configured")
    assert PRIVATE not in refused.text and PRIVATE not in caplog.text


async def test_a_refused_setting_is_invalid_without_the_validators_own_text(api, host):
    states, enable = api
    assert (await enable()).status_code == 200
    host.error = ValueError(PRIVATE)
    assert (await states())[KEY] == "invalid_settings"
    with pytest.raises(ValueError) as refused:
        registry.validate_settings(KEY, {})
    assert PRIVATE not in str(refused.value)


async def test_a_refused_setting_answers_the_activation_without_private_text(api, host):
    _states, enable = api
    host.error = ValueError(PRIVATE)
    refused = await enable()
    assert (refused.status_code, refused.json()["detail"]["code"]) == (422, "settings_invalid")
    assert PRIVATE not in refused.text


@pytest.mark.parametrize("ready", [False, None, "yes", OSError(PRIVATE)])
async def test_a_provider_without_a_review_check_reports_its_own_health(api, host, ready):
    states, enable = api
    host.ready = ready
    refused = await enable()
    assert (refused.status_code, refused.json()["detail"]["code"]) == (409, "integration_unavailable")
    host.ready = True
    assert (await enable()).status_code == 200
    assert (await states())[KEY] == "ready"
    host.ready = ready
    assert (await states())[KEY] == "unhealthy"


@pytest.mark.parametrize("next_version", ["removed", "offers_review"])
async def test_reading_the_diff_does_not_enroll_a_report_in_reviews(db, tmp_path, host, next_version):
    host.install(replace(REPORTS, permissions=("review.diff.read",)))
    run, _session, _root = await _due(db, tmp_path)
    await _enable(db, run, KEY)
    if next_version == "removed":
        registry.install_integrations(())
    else:
        host.install(REVIEWS)
    assert await with_integrations(None)(db, run) is None
