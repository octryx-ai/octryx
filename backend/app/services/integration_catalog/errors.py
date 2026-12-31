"""Refusals of the Workspace integration catalog, each with a stable code."""

from __future__ import annotations

from typing import Any


class CatalogError(Exception):
    def __init__(self, code: str, message: str, status: int, **extra: Any) -> None:
        super().__init__(message)
        self.code, self.message, self.status, self.extra = code, message, status, extra

    def detail(self) -> dict[str, Any]:
        return {"state": "denied", "code": self.code, "message": self.message, **self.extra}


def unknown_integration() -> CatalogError:
    return CatalogError("integration_unknown", "This installation offers no such integration.", 404)


def not_configured() -> CatalogError:
    return CatalogError("integration_not_configured", "The integration is not configured in this Workspace.", 404)


def revision_conflict() -> CatalogError:
    return CatalogError("revision_conflict", "The configuration changed meanwhile; read it again.", 409)


def manifest_changed(current_digest: str) -> CatalogError:
    return CatalogError("manifest_changed", "The integration differs from the one you reviewed; review it again.", 409,
                        manifest_digest=current_digest)


def consent_required(permissions: list[str]) -> CatalogError:
    return CatalogError("consent_required", "Enabling needs consent to exactly the permissions of the manifest.", 422,
                        required_permissions=permissions)


def settings_invalid(reason: str) -> CatalogError:
    return CatalogError("settings_invalid", reason, 422)


def settings_secret(keys: list[str]) -> CatalogError:
    return CatalogError("settings_secret", "Settings are public and must not hold a credential.", 422, settings=keys)


def integration_unavailable() -> CatalogError:
    return CatalogError("integration_unavailable", "The integration is not ready with these settings.", 409)


__all__ = ["CatalogError", "consent_required", "integration_unavailable", "manifest_changed", "not_configured",
           "revision_conflict", "settings_invalid", "settings_secret", "unknown_integration"]
