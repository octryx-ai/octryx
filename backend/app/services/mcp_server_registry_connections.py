"""Runtime side of a registered MCP server: connect, disconnect, delete, list its tools."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.security.compliance_audit import (
    AUDIT_CONNECTOR_ACCESS,
    OUTCOME_ALLOWED,
    OUTCOME_BLOCKED,
)
from .mcp_activation_runtime import (
    ActivationCredential,
    activation_credential,
    credentialed_config,
    refused_error,
    runtime_name,
    was_refused,
)
from .mcp_audit_vocabulary import (
    ACTION_CONNECTED,
    ACTION_CONNECTION_FAILED,
    ACTION_DELETED,
    ACTION_DISCONNECTED,
    BLOCK_CREDENTIAL_MISSING,
    BLOCK_RUNTIME_NAME_CONFLICT,
    connect_blocked,
)
from .mcp_server_registry import (
    RegistrationChange,
    audit_registration_change,
    get_scoped_registration,
    mcp_server_readiness,
)
from .mcp_server_registry_config import (
    end_registration_runtimes,
    end_runtime,
    registration_is_connected,
    runtime_registration_id,
)

_CONNECTING: dict[tuple[int, str], asyncio.Lock] = {}  # per event loop: a lock binds to the loop that waits on it


async def connect_mcp_server(
    db: AsyncSession,
    *,
    name: str,
    workspace_id: str,
    catalog: dict[str, dict[str, Any]],
    actor_user_id: str | None,
    mcp_client_manager: Any,
) -> dict[str, Any]:
    registration, readiness = await mcp_server_readiness(
        db,
        name=name,
        workspace_id=workspace_id,
        catalog=catalog,
    )
    if not readiness.ready or readiness.config is None:
        # A switched-off or no longer allowed server keeps no Workspace session of it open.
        await end_runtime(mcp_client_manager, runtime_name(registration, workspace_id))
        await _blocked(db, registration, actor_user_id, readiness.reason)
        raise HTTPException(status_code=409, detail=f"MCP server is not ready: {readiness.reason}")
    try:
        credential = await activation_credential(db, registration, workspace_id, mcp_client_manager)
    except HTTPException:
        await _blocked(db, registration, actor_user_id, BLOCK_CREDENTIAL_MISSING)
        raise
    runtime = credential.runtime_name if credential is not None else registration.name
    # One connect per runtime at a time: two at once would each start a runner and one would leak.
    async with _CONNECTING.setdefault((id(asyncio.get_running_loop()), runtime), asyncio.Lock()):
        return await _open(db, registration, readiness, credential, runtime, actor_user_id, mcp_client_manager)


async def _open(db: AsyncSession, registration: Any, readiness: Any, credential: ActivationCredential | None,
                runtime: str, actor_user_id: str | None, mcp_client_manager: Any) -> dict[str, Any]:
    runtime_id = runtime_registration_id(mcp_client_manager, runtime)
    runtime_connected = await mcp_client_manager.is_connected(runtime)
    if runtime_connected and runtime_id != registration.id:
        await _blocked(db, registration, actor_user_id, BLOCK_RUNTIME_NAME_CONFLICT)
        raise HTTPException(status_code=409, detail="MCP runtime name is occupied by another ownership scope")
    if runtime_connected:
        tools = mcp_client_manager.get_tools(runtime)
        return {"name": registration.name, "runtime_name": runtime, "connected": True, "tool_count": len(tools),
                **readiness.public()}
    await end_runtime(mcp_client_manager, runtime)  # a dead session left registered would leak its runner and client
    config = readiness.config
    if credential is not None:
        config = await credentialed_config(db, config, credential)
    mcp_client_manager.register_server(config)
    connected = await mcp_client_manager.connect(runtime)
    change = RegistrationChange(
        ACTION_CONNECTED if connected else ACTION_CONNECTION_FAILED,
        event_type=AUDIT_CONNECTOR_ACCESS,
        outcome=OUTCOME_ALLOWED if connected else OUTCOME_BLOCKED,
    )
    await audit_registration_change(db, registration, change, actor_user_id=actor_user_id)
    await db.commit()
    if not connected:
        refused = credential is not None and was_refused(mcp_client_manager, runtime)
        mcp_client_manager.unregister_server(runtime)
        if refused:
            raise refused_error()
        raise HTTPException(status_code=502, detail=f"Failed to connect to MCP server '{registration.name}'")
    tools = mcp_client_manager.get_tools(runtime)
    return {"name": registration.name, "runtime_name": runtime, "connected": True, "tool_count": len(tools),
            **readiness.public()}


async def _blocked(db: AsyncSession, registration: Any, actor_user_id: str | None, reason: str) -> None:
    change = RegistrationChange(connect_blocked(reason), event_type=AUDIT_CONNECTOR_ACCESS, outcome=OUTCOME_BLOCKED)
    await audit_registration_change(db, registration, change, actor_user_id=actor_user_id)
    await db.commit()


async def disconnect_mcp_server(
    db: AsyncSession,
    *,
    name: str,
    workspace_id: str,
    actor_user_id: str | None,
    mcp_client_manager: Any,
) -> dict[str, Any]:
    registration = await get_scoped_registration(db, name=name, workspace_id=workspace_id)
    disconnected = False
    for runtime in (registration.name, runtime_name(registration, workspace_id)):
        if runtime_registration_id(mcp_client_manager, runtime) == registration.id:
            disconnected = await mcp_client_manager.disconnect(runtime) or disconnected
            mcp_client_manager.unregister_server(runtime)
    change = RegistrationChange(ACTION_DISCONNECTED, event_type=AUDIT_CONNECTOR_ACCESS)
    await audit_registration_change(db, registration, change, actor_user_id=actor_user_id)
    await db.commit()
    return {"name": registration.name, "connected": False, "disconnected": disconnected}


async def delete_mcp_server(
    db: AsyncSession,
    *,
    name: str,
    workspace_id: str,
    actor_user_id: str | None,
    mcp_client_manager: Any,
) -> dict[str, Any]:
    registration = await get_scoped_registration(db, name=name, workspace_id=workspace_id)
    await end_registration_runtimes(mcp_client_manager, registration.id)
    await audit_registration_change(db, registration, RegistrationChange(ACTION_DELETED), actor_user_id=actor_user_id)
    await db.delete(registration)
    await db.commit()
    return {"name": registration.name, "deleted": True}


async def list_mcp_server_tools(
    db: AsyncSession,
    *,
    name: str,
    workspace_id: str,
    mcp_client_manager: Any,
) -> list[dict[str, Any]]:
    runtime = await connected_runtime(db, name=name, workspace_id=workspace_id, mcp_client_manager=mcp_client_manager)
    if runtime is None:
        raise HTTPException(status_code=409, detail=f"MCP server '{name}' is not connected")
    tools = mcp_client_manager.get_tools(runtime)
    return [{"name": tool.name, "description": tool.description, "server_name": name} for tool in tools]


async def mcp_server_is_connected(
    db: AsyncSession,
    *,
    name: str,
    workspace_id: str,
    mcp_client_manager: Any,
) -> bool:
    return await connected_runtime(db, name=name, workspace_id=workspace_id,
                                   mcp_client_manager=mcp_client_manager) is not None


async def connected_runtime(db: AsyncSession, *, name: str, workspace_id: str, mcp_client_manager: Any) -> str | None:
    registration = await get_scoped_registration(db, name=name, workspace_id=workspace_id)
    credential = await activation_credential(db, registration, workspace_id, mcp_client_manager)
    if credential is None:
        connected = await registration_is_connected(registration, mcp_client_manager=mcp_client_manager)
        return registration.name if connected else None
    runtime = credential.runtime_name
    owned = runtime_registration_id(mcp_client_manager, runtime) == registration.id
    return runtime if owned and await mcp_client_manager.is_connected(runtime) else None
