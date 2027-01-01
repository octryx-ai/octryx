"""The state of an integration in a Workspace, computed from its entry and what the installation offers now."""

from __future__ import annotations

import logging
from typing import Any, Final

from octryx_plugins.integrations import IntegrationManifest

from ...models.integration.catalog import WorkspaceIntegrationEntry
from . import registry

logger = logging.getLogger(__name__)

NOT_CONFIGURED: Final = "not_configured"
DISABLED: Final = "disabled"
READY: Final = "ready"
MISSING: Final = "missing"  # enabled, but this installation no longer offers it
CHANGED: Final = "changed"  # enabled, but the manifest is not the one consented to
INVALID_SETTINGS: Final = "invalid_settings"
UNHEALTHY: Final = "unhealthy"


def is_ready(key: str, settings: dict[str, Any]) -> bool:
    try:
        return registry.health(key, settings) == registry.HEALTH_READY
    except Exception as error:  # one broken integration must not hide the others
        logger.warning("Health check of integration %s failed: %s", key, type(error).__name__)
        return False


def consent_is_current(entry: WorkspaceIntegrationEntry, manifest: IntegrationManifest) -> bool:
    return (entry.manifest_digest == manifest.digest and entry.version == manifest.version
            and entry.capabilities_json == list(manifest.capabilities)
            and sorted(entry.permissions_json or []) == sorted(manifest.permissions))


def state_of(entry: WorkspaceIntegrationEntry | None, manifest: IntegrationManifest | None) -> str:
    if entry is None:
        return NOT_CONFIGURED
    if not entry.enabled:
        return DISABLED
    if manifest is None:
        return MISSING
    if not consent_is_current(entry, manifest):
        return CHANGED
    try:
        settings = registry.validate_settings(entry.integration_key, dict(entry.settings_json or {}))
    except ValueError:
        return INVALID_SETTINGS
    except Exception as error:  # a broken validator says nothing about the settings
        logger.warning("Settings check of integration %s failed: %s", entry.integration_key, type(error).__name__)
        return UNHEALTHY
    return READY if is_ready(entry.integration_key, settings) else UNHEALTHY


__all__ = ["CHANGED", "DISABLED", "INVALID_SETTINGS", "MISSING", "NOT_CONFIGURED", "READY", "UNHEALTHY",
           "consent_is_current", "is_ready", "state_of"]
