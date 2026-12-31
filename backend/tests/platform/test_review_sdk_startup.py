from types import SimpleNamespace

import pytest
from octryx_plugins.integrations import IntegrationManifest

from app import runtime_bootstrap, runtime_setup
from app.runtime_lifecycle import get_platform_runtime, replace_platform_runtime_for_tests
from app.services.integration_catalog import registry, store
from app.services.integration_catalog.registry import IntegrationProvider
from app.services.workflow_runs.review.checks import ReviewChecks

CONFLICTS = "octryx.conflict-markers"
RUN = SimpleNamespace(project_id="workspace", context={})


@pytest.fixture
def bound(monkeypatch):
    previous = get_platform_runtime() if runtime_bootstrap.platform_runtime_installed() else None
    replace_platform_runtime_for_tests(None)
    for name in ("configure_persistent_process_runtime", "configure_durable_process_runtime"):
        monkeypatch.setattr(runtime_setup, name, lambda sessions: None)
    worker, factories = runtime_setup.ReviewWorker, []

    def capture(factory, *, review_checks, proposal_steps):
        factories.append(review_checks)
        assert proposal_steps == (runtime_setup.draft_due, runtime_setup.prove_due)
        return worker(factory, review_checks=review_checks, proposal_steps=proposal_steps)

    monkeypatch.setattr(runtime_setup, "ReviewWorker", capture)
    yield factories
    replace_platform_runtime_for_tests(previous)
    registry.install_integrations(())


def _enabled(monkeypatch, *keys):
    async def entries(db, workspace_id):
        assert workspace_id == RUN.project_id
        manifests = [registry.catalog().get(key) for key in keys]
        return [SimpleNamespace(integration_key=item.key, enabled=True, manifest_digest=item.digest,
                                capabilities_json=list(item.capabilities),
                                version=item.version, permissions_json=list(item.permissions), settings_json={})
                for item in manifests]

    monkeypatch.setattr(store, "entries", entries)


async def test_the_worker_asks_the_catalog_without_any_host_configuration(bound, monkeypatch):
    runtime_bootstrap.bootstrap_platform_runtime(object())
    (factory,) = bound
    _enabled(monkeypatch)
    assert await factory(None, RUN) is None
    _enabled(monkeypatch, CONFLICTS)
    assert (await factory(None, RUN)).required == (CONFLICTS,)


async def test_checks_are_injected_at_first_boot_and_never_replaced_silently(bound, monkeypatch):
    own = SimpleNamespace(key="own")

    async def configured(db, run):
        return ReviewChecks((own,), ("own",), "expected")

    runtime = runtime_bootstrap.bootstrap_platform_runtime(object(), review_checks=configured)
    (factory,) = bound
    _enabled(monkeypatch, CONFLICTS)
    checks = await factory(None, RUN)
    assert checks.checks[0] is own
    assert (checks.required, checks.expected_revision) == (("own", CONFLICTS), "expected")
    assert runtime_bootstrap.bootstrap_platform_runtime(object()) is runtime
    with pytest.raises(RuntimeError, match="already"):
        runtime_bootstrap.bootstrap_platform_runtime(object(), review_checks=configured)


def test_host_integrations_are_installed_at_first_boot_only(bound):
    manifest = IntegrationManifest("example.reports", "Reports", "1.0.0", ("report.export",), ())
    provider = IntegrationProvider(manifest)
    runtime_bootstrap.bootstrap_platform_runtime(object(), integrations=(provider,))
    assert registry.catalog().get("example.reports") is manifest
    assert registry.catalog().get(CONFLICTS) is not None
    with pytest.raises(RuntimeError, match="already"):
        runtime_bootstrap.bootstrap_platform_runtime(object(), integrations=(provider,))
