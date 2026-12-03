"""Whether an API key's scopes admit the route it calls (``route_scopes``)."""

from __future__ import annotations

from .route_scopes import ANY_KEY, NO_KEY, required_scope

ADMIN_SCOPE = "admin"
BROAD_READ = "read"
BROAD_WRITE = "write"
# The broad scopes never reach another key's records.
KEY_MANAGEMENT_PREFIX = "api_keys:"


def key_grants(scopes: list[str] | None, required: str) -> bool:
    if required == NO_KEY:
        return False
    if required == ANY_KEY:
        return True
    held = {str(scope or "").strip().lower() for scope in scopes or []}
    if required in held or ADMIN_SCOPE in held:
        return True
    if required == ADMIN_SCOPE or required.startswith(KEY_MANAGEMENT_PREFIX):
        return False
    return (BROAD_READ if required == BROAD_READ or required.endswith(":read") else BROAD_WRITE) in held


def key_route_refusal(method: str, route_path: str, scopes: list[str] | None) -> dict | None:
    required = required_scope(method, route_path)
    if required is not None and key_grants(scopes, required):
        return None
    if required is None or required == NO_KEY:
        return {"state": "denied", "code": "scope_missing", "required_scope": None,
                "message": "This route does not accept API keys."}
    return {"state": "denied", "code": "scope_missing", "required_scope": required,
            "message": f"The API key lacks the scope {required}."}


__all__ = ["key_grants", "key_route_refusal"]
