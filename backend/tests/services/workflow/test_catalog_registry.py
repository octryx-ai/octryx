"""The host's trusted integrations: built-in ones, those an entry point adds, and what the registry refuses."""

from __future__ import annotations

from dataclasses import dataclass

import pytest
from octryx_plugins.integrations import IntegrationManifest, Setting
from octryx_review.engine import CheckResult

from app.services.integration_catalog import registry
from app.services.integration_catalog.registry import IntegrationProvider

CONFLICTS, WHITESPACE = "octryx.conflict-markers", "octryx.trailing-whitespace"
KEY = "example.limits"


@dataclass(frozen=True)
class Limits:
    key: str = KEY

    def check(self, request):
        return CheckResult()


def _manifest(key=KEY, capabilities=("review.check",), permissions=("review.diff.read",)):
    return IntegrationManifest(key, "Limits", "2.0.0", capabilities, permissions,
                               (Setting("limit", "integer", "Limit", 5),))


def _positive(settings):
    if settings["limit"] < 1:
        raise ValueError("Setting 'limit' must be positive.")


@pytest.fixture(autouse=True)
def _built_in_only():
    yield
    registry.install_integrations(())


def test_the_built_in_integrations_ask_for_the_diff_and_nothing_else():
    found = {item.key: item for item in registry.catalog().all()}
    assert set(found) == {CONFLICTS, WHITESPACE}
    for key, manifest in found.items():
        assert (manifest.version, manifest.capabilities, manifest.permissions) == (
            "1.0.0", ("review.check",), ("review.diff.read",))
        assert registry.validate_settings(key, {}) == {"enabled_in_tests": True}
        assert registry.health(key, {"enabled_in_tests": False}) == "ready"
        assert registry.review_check(key, {}).key == key


def test_a_host_adds_its_own_provider_beside_the_built_in_ones():
    registry.install_integrations([IntegrationProvider(_manifest(), lambda settings: Limits(), _positive)])
    assert [item.key for item in registry.catalog().all()] == [KEY, CONFLICTS, WHITESPACE]
    assert registry.validate_settings(KEY, {"limit": 7}) == {"limit": 7}
    assert isinstance(registry.review_check(KEY, {}), Limits)
    with pytest.raises(ValueError, match="refuses these settings"):
        registry.validate_settings(KEY, {"limit": 0})
    assert registry.health(KEY, {"limit": 0}) == "unavailable"


def test_a_built_in_integration_cannot_be_replaced():
    provider = IntegrationProvider(_manifest(CONFLICTS), lambda settings: Limits(CONFLICTS))
    with pytest.raises(ValueError, match="more than once"):
        registry.install_integrations([provider])
    assert registry.catalog().get(CONFLICTS).version == "1.0.0"


@pytest.mark.parametrize(("manifest", "factory"), [
    (_manifest(), None),
    (_manifest(permissions=()), lambda settings: Limits()),
    (_manifest(capabilities=("report.export",)), lambda settings: Limits()),
])
def test_a_provider_must_offer_what_its_manifest_declares(manifest, factory):
    with pytest.raises(ValueError, match=KEY):
        IntegrationProvider(manifest, factory)


@pytest.mark.parametrize("values", [{"enabled_in_tests": "yes"}, {"enabled_in_tests": 1}, {"other": True}, None])
def test_invalid_settings_are_refused(values):
    with pytest.raises(ValueError):
        registry.validate_settings(CONFLICTS, values)
    assert registry.health(CONFLICTS, values) == "unavailable"


def test_an_unknown_integration_is_unavailable():
    assert registry.health("example.unknown", {}) == "unavailable"
    with pytest.raises(ValueError):
        registry.validate_settings("example.unknown", {})


def _broken(settings):
    raise OSError("private detail")


@pytest.mark.parametrize("factory", [_broken, lambda settings: Limits("example.other"), lambda settings: None])
def test_a_check_that_cannot_be_built_is_unavailable(factory, caplog):
    registry.install_integrations([IntegrationProvider(_manifest(), factory)])
    assert registry.health(KEY, {}) == "unavailable"
    assert "private detail" not in caplog.text


def test_an_integration_without_a_review_check_can_be_ready():
    registry.install_integrations([IntegrationProvider(_manifest(capabilities=("report.export",), permissions=()))])
    assert registry.health(KEY, {}) == "ready"
    with pytest.raises(ValueError, match="review check"):
        registry.review_check(KEY, {})
