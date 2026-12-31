"""Read and change which catalog integrations a Workspace uses. Enabling records consent to one exact manifest;
disabling withdraws it and always works, also when the integration is gone or broken."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from octryx_plugins.integrations import IntegrationManifest
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import User
from ...models.integration.catalog import WorkspaceIntegrationEntry
from ...time_utils import ensure_utc
from ..audit_trail.config_changes import record_admin_config_audit
from ..redaction_policy import is_secret_setting
from ..workspace_authorization import authorize_workspace
from . import errors, registry, store
from .health import is_ready, state_of

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Change:
    enabled: bool
    expected_revision: int
    expected_id: str | None = None  # the entry that was read: one removed and added again restarts its revisions
    settings: dict[str, Any] | None = None  # None keeps the stored settings
    manifest_digest: str | None = None
    permissions: list[str] | None = None


def _view(key: str, entry: WorkspaceIntegrationEntry | None, manifest: IntegrationManifest | None) -> dict[str, Any]:
    configuration = None
    if entry is not None:
        configuration = {
            "enabled": entry.enabled, "version": entry.version, "manifest_digest": entry.manifest_digest,
            "permissions": list(entry.permissions_json or []), "settings": dict(entry.settings_json or {}),
            "updated_at": ensure_utc(entry.updated_at).isoformat() if entry.updated_at else None,
            "updated_by": entry.updated_by,
        }
    return {
        "key": key,
        "state": state_of(entry, manifest),
        "entry_id": entry.id if entry is not None else None,
        "revision": entry.revision if entry is not None else 0,
        "update_available": bool(entry and manifest and entry.manifest_digest != manifest.digest),
        "manifest": {**manifest.as_dict(), "digest": manifest.digest} if manifest is not None else None,
        "configuration": configuration,
    }


async def _entry(db: AsyncSession, workspace_id: str, key: str) -> WorkspaceIntegrationEntry | None:
    return next((row for row in await store.entries(db, workspace_id) if row.integration_key == key), None)


async def list_catalog(db: AsyncSession, user: User, workspace_id: str) -> list[dict[str, Any]]:
    workspace_id = await authorize_workspace(db, current_user=user, workspace_id=workspace_id, require_author=False)
    offered = {manifest.key: manifest for manifest in registry.catalog().all()}
    configured = {row.integration_key: row for row in await store.entries(db, workspace_id)}
    return [_view(key, configured.get(key), offered.get(key)) for key in sorted(offered.keys() | configured.keys())]


async def read_integration(db: AsyncSession, user: User, workspace_id: str, key: str) -> dict[str, Any]:
    workspace_id = await authorize_workspace(db, current_user=user, workspace_id=workspace_id, require_author=False)
    entry, manifest = await _entry(db, workspace_id, key), registry.catalog().get(key)
    if entry is None and manifest is None:
        raise errors.unknown_integration()
    return _view(key, entry, manifest)


def _require_current(entry: WorkspaceIntegrationEntry | None, expected_id: str | None, expected_revision: int) -> None:
    current = (entry.id, entry.revision) if entry is not None else (None, 0)
    if (expected_id, expected_revision) != current:
        raise errors.revision_conflict()


def _settings(key: str, values: dict[str, Any]) -> dict[str, Any]:
    try:
        settings = registry.validate_settings(key, values)
    except ValueError as error:
        raise errors.settings_invalid(str(error)) from None
    except Exception as error:  # a broken validator says nothing about the settings
        logger.warning("Settings check of integration %s failed: %s", key, type(error).__name__)
        raise errors.integration_unavailable() from None
    secret = sorted(name for name, value in settings.items() if isinstance(value, str) and value
                    and is_secret_setting(name, value))
    if secret:
        raise errors.settings_secret(secret)
    return settings


def _enabled_values(key: str, change: Change, manifest: IntegrationManifest | None,
                    stored: dict[str, Any]) -> dict[str, Any]:
    if manifest is None:
        raise errors.unknown_integration()
    required = list(manifest.permissions)
    if change.manifest_digest is None or change.permissions is None:
        raise errors.consent_required(required)
    if change.manifest_digest != manifest.digest:
        raise errors.manifest_changed(manifest.digest)
    if sorted(change.permissions) != sorted(required):
        raise errors.consent_required(required)
    settings = _settings(key, stored if change.settings is None else change.settings)
    if not is_ready(key, settings):
        raise errors.integration_unavailable()
    return {"enabled": True, "manifest_digest": manifest.digest, "version": manifest.version, "settings": settings,
            "permissions": required, "capabilities": list(manifest.capabilities)}


def _disabled_values(key: str, change: Change, manifest: IntegrationManifest | None,
                     entry: WorkspaceIntegrationEntry | None) -> dict[str, Any]:
    if change.permissions:
        raise errors.CatalogError("permissions_not_allowed", "A disabled integration holds no permissions.", 422)
    if entry is not None and change.settings is None:
        return {"enabled": False, "manifest_digest": entry.manifest_digest, "version": entry.version,
                "settings": dict(entry.settings_json or {}), "permissions": [], "capabilities": []}
    if manifest is None:
        raise errors.unknown_integration()
    if change.manifest_digest is not None and change.manifest_digest != manifest.digest:
        raise errors.manifest_changed(manifest.digest)
    return {"enabled": False, "manifest_digest": manifest.digest, "version": manifest.version,
            "settings": _settings(key, change.settings or {}), "permissions": [], "capabilities": []}


def _audit_state(entry: WorkspaceIntegrationEntry | None) -> dict[str, Any] | None:
    if entry is None:
        return None
    return {"enabled": entry.enabled, "version": entry.version, "manifest_digest": entry.manifest_digest,
            "permissions": list(entry.permissions_json or []), "revision": entry.revision}


def _audit(db: AsyncSession, user_id: str, workspace_id: str, key: str, action: str, *,
           before: dict[str, Any] | None, after: dict[str, Any] | None, changed_settings: list[str]) -> None:
    # Names of changed settings only: their values stay out of the audit trail.
    record_admin_config_audit(db, actor_user_id=user_id, action=f"integration_catalog.{action}",
                              resource_type="integration_catalog_entry", resource_id=key, before=before, after=after,
                              project_id=workspace_id, details={"changed_settings": changed_settings})


def _changed(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    return sorted(name for name in before.keys() | after.keys()
                  if name not in before or name not in after or before[name] != after[name])


async def configure_integration(db: AsyncSession, user: User, workspace_id: str, key: str,
                                change: Change) -> dict[str, Any]:
    workspace_id = await authorize_workspace(db, current_user=user, workspace_id=workspace_id, require_author=True)
    user_id = user.id
    entry, manifest = await _entry(db, workspace_id, key), registry.catalog().get(key)
    if entry is None and manifest is None:
        raise errors.unknown_integration()
    _require_current(entry, change.expected_id, change.expected_revision)
    # Copied before saving: the store changes the same row.
    before, old_settings = _audit_state(entry), dict(entry.settings_json or {}) if entry is not None else {}
    values = (_enabled_values(key, change, manifest, old_settings) if change.enabled
              else _disabled_values(key, change, manifest, entry))
    try:
        saved = await store.save(db, workspace_id, key, expected_id=change.expected_id,
                                 expected_revision=change.expected_revision, actor_id=user_id, **values)
    except store.RevisionConflict:
        await db.rollback()
        raise errors.revision_conflict() from None
    _audit(db, user_id, workspace_id, key, "enabled" if change.enabled else "disabled", before=before,
           after=_audit_state(saved), changed_settings=_changed(old_settings, values["settings"]))
    # Built before the commit: afterwards another admin may already have changed or removed the row.
    view = _view(key, saved, manifest)
    await db.commit()
    return view


async def remove_integration(db: AsyncSession, user: User, workspace_id: str, key: str, *, expected_id: str,
                             expected_revision: int) -> None:
    workspace_id = await authorize_workspace(db, current_user=user, workspace_id=workspace_id, require_author=True)
    user_id = user.id
    entry = await _entry(db, workspace_id, key)
    if entry is None:
        raise errors.not_configured()
    _require_current(entry, expected_id, expected_revision)
    before, old_settings = _audit_state(entry), dict(entry.settings_json or {})
    try:
        await store.remove(db, workspace_id, key, expected_id=expected_id, expected_revision=expected_revision)
    except store.RevisionConflict:
        await db.rollback()
        raise errors.revision_conflict() from None
    _audit(db, user_id, workspace_id, key, "removed", before=before, after=None, changed_settings=sorted(old_settings))
    await db.commit()


__all__ = ["Change", "configure_integration", "list_catalog", "read_integration", "remove_integration"]
