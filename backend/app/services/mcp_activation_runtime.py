"""An image plugin's MCP server runs once per Workspace activation, carrying only that activation's token."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

import httpx
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import McpServerRegistration, PluginInstall
from ..plugins.mcp.models import MCPServerConfig
from .mcp_audit_vocabulary import BLOCK_CREDENTIAL_MISSING as CREDENTIAL_MISSING

CREDENTIAL_REFUSED = "mcp_credential_refused"  # audited as the connect's connection_failed
REFUSED_STATUSES = frozenset({401, 403})
CREDENTIAL_KEY = "credential_id"
REVISION_KEY = "registration_revision"


@dataclass(frozen=True)
class ActivationCredential:
    runtime_name: str
    install: PluginInstall
    entry_id: str
    revision: int


def _missing() -> HTTPException:
    return HTTPException(status_code=409, detail=f"{CREDENTIAL_MISSING}: this Workspace's activation of the plugin "
                                                 "has no MCP token; a Workspace admin issues one in the plugin's panel")


def refused_error() -> HTTPException:
    return HTTPException(status_code=403, detail=f"{CREDENTIAL_REFUSED}: the MCP server does not accept this "
                                                 "Workspace's token; configure the token in the companion service")


def runtime_name(registration: McpServerRegistration, workspace_id: str) -> str:
    return f"{registration.name}@{workspace_id}"


async def activation_credential(db: AsyncSession, registration: McpServerRegistration, workspace_id: str,
                                manager: Any) -> ActivationCredential | None:
    from .plugins.mcp_credential import image_server, serving_activation, token_entry

    if not await image_server(db, registration.id):
        return None
    name = runtime_name(registration, workspace_id)
    install = await serving_activation(db, registration.id, workspace_id)
    entry = await token_entry(db, install) if install is not None else None
    live, revision = manager.get_server(name), int(registration.revision or 0)
    stamp = dict(live.metadata or {}) if live is not None else {}
    current = (entry is not None and registration.is_active and stamp.get(CREDENTIAL_KEY) == entry.id
               and stamp.get(REVISION_KEY) == revision)
    if live is not None and not current:
        # A replaced or revoked token, a changed or switched-off server (also by another replica): the session ends.
        manager.unregister_server(name)
    if install is None or entry is None:
        raise _missing()
    return ActivationCredential(name, install, entry.id, revision)


async def credentialed_config(db: AsyncSession, config: MCPServerConfig,
                              credential: ActivationCredential) -> MCPServerConfig:
    from .plugins.mcp_credential import reveal_token

    token = await reveal_token(db, credential.install)
    if not token:
        raise _missing()
    return replace(config, name=credential.runtime_name,
                   headers={**config.headers, "Authorization": f"Bearer {token}"},
                   metadata={**config.metadata, CREDENTIAL_KEY: credential.entry_id, REVISION_KEY: credential.revision})


def _status(error: BaseException | None) -> int | None:
    pending, seen = [error], set()
    while pending:
        current = pending.pop()
        if current is None or id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(current, httpx.HTTPStatusError):
            return current.response.status_code
        pending.extend(getattr(current, "exceptions", ()))
        pending.extend((current.__cause__, current.__context__))
    return None


def was_refused(manager: Any, name: str) -> bool:
    return _status(manager.failures.pop(name, None)) in REFUSED_STATUSES


def named_refusal(manager: Any, server_name: str, runtime: str, result: Any) -> Any:
    # Only a Workspace's own session of a plugin's server answers with a credential refusal.
    if runtime == server_name or not isinstance(result, dict) or not result.get("error"):
        return result
    if was_refused(manager, runtime):
        manager.unregister_server(runtime)
        return {**result, "error": str(refused_error().detail), "reason": CREDENTIAL_REFUSED}
    return result


def credential_refusal(error: HTTPException) -> dict[str, Any] | None:
    detail = str(error.detail)
    code = next((code for code in (CREDENTIAL_MISSING, CREDENTIAL_REFUSED) if detail.startswith(f"{code}:")), None)
    return {"error": detail, "reason": code, "source": "mcp", "error_category": "credential"} if code else None


__all__ = ["CREDENTIAL_MISSING", "CREDENTIAL_REFUSED", "ActivationCredential", "activation_credential",
           "credential_refusal", "credentialed_config", "named_refusal", "refused_error", "runtime_name", "was_refused"]
