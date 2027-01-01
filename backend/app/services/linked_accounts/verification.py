"""A Workspace connection confirms a linked account, or finds one by email, with the lookups its pack offers."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.tool_contracts.context import ToolContext

from ...models import User, UserLinkedAccount
from ..access_control import WORKSPACE_NOT_FOUND_MESSAGE
from ..named_connections.contract import DEFAULT_CONNECTION_NAME
from ..named_connections.descriptors import descriptor_for_tool
from ..named_connections.route_plan import CONNECTION_PARAM
from ..named_connections.routes_model import routes_of
from ..named_connections.service_config import usable_connection_ids
from ..project.service import get_project_config
from ..run_capability.declared import SOURCE_FLOW_DEFINITION, declared_run_capability
from ..work_item_scope import work_scope_project_ids
from .contract import STATUS_FAILED, STATUS_VERIFIED, LinkedAccountError, Platform, platform
from .store import identifier_of, mark_verification

# The governed tool call (policy, approval, connection routing), supplied by the route that serves the check.
ExecuteTool = Callable[[str, dict[str, Any], ToolContext], Awaitable[Any]]


@dataclass(slots=True)
class Lookup:
    tool: str
    reachable: bool
    users: list[dict[str, Any]]
    error: str = ""
    connection: str | None = None


async def _scope_check(db: AsyncSession, actor: User, project_id: str) -> None:
    if not str(project_id or "").strip():
        raise LinkedAccountError("workspace_required", "Choose the Workspace whose connection checks the account.")
    scope = await work_scope_project_ids(db, actor)
    if scope is not None and project_id not in scope:
        # The answer of an unknown Workspace: an outsider never learns whether a Workspace exists.
        raise LinkedAccountError("project_not_found", WORKSPACE_NOT_FOUND_MESSAGE, 404)


async def _context(db: AsyncSession, actor: User, project_id: str) -> ToolContext:
    return ToolContext(
        user_id=actor.id, project_ids=[project_id], roles=[], session_id=f"linked-account-{uuid.uuid4().hex[:12]}",
        project_config=await get_project_config(project_id, db), db=db,
        run_capability=declared_run_capability(None, source=SOURCE_FLOW_DEFINITION).tool_context_state(),
    )


async def _lookup(context: ToolContext, tool: str, arguments: dict[str, Any], execute: ExecuteTool) -> Lookup:
    try:
        from ...fence_marks import unfenced_result

        result = unfenced_result(await execute(tool, arguments, context))
    except Exception as error:  # a connection that cannot answer is no verdict on the account
        return Lookup(tool, False, [], f"{type(error).__name__}")
    payload = result if isinstance(result, dict) else {}
    if payload.get("approval_required"):
        return Lookup(tool, False, [], "the Workspace's tool approval policy holds this lookup for an approval")
    if payload.get("error") or str(payload.get("status") or "").lower() in {"error", "denied", "blocked", "failed"}:
        error = payload.get("error")
        text = error.get("message") if isinstance(error, dict) else error
        return Lookup(tool, False, [], str(text or payload.get("status") or "the lookup failed")[:300])
    return Lookup(tool, True, [item for item in payload.get("users") or [] if isinstance(item, dict)])


async def _lookups(context: ToolContext, tool: str, arguments: dict[str, Any], execute: ExecuteTool) -> list[Lookup]:
    descriptor = descriptor_for_tool(tool)
    connections = usable_connection_ids(descriptor.connector, context.project_config) if descriptor else []
    if not connections:  # none with a target: the router answers why (not configured, refused, ...)
        return [await _lookup(context, tool, arguments, execute)]
    # Tools take the routing alias, but the proof belongs to the actual connection.
    default = routes_of(context.project_config).default_of(descriptor.connector)
    results = []
    for connection in connections:
        result = await _lookup(context, tool, {**arguments, CONNECTION_PARAM: connection}, execute)
        result.connection = default.id if default and connection == DEFAULT_CONNECTION_NAME else connection
        results.append(result)
    return results


async def verify_account(db: AsyncSession, row: UserLinkedAccount, *, project_id: str, actor: User,
                         execute: ExecuteTool) -> dict[str, Any]:
    spec, identifier = platform(row.platform), identifier_of(row)
    label = spec.label
    if not spec.lookups:
        raise LinkedAccountError("not_verifiable", f"The {label} connection offers no account lookup; the account is "
                                 "used as entered and the SCM reports an unknown reviewer.", 409)
    await _scope_check(db, actor, project_id)
    context = await _context(db, actor, project_id)
    errors: list[str] = []
    for offered in spec.lookups:
        tool = offered.tool
        lookups = await _lookups(context, tool, offered.arguments(identifier), execute)
        reachable = [lookup for lookup in lookups if lookup.reachable]
        if not reachable:
            errors.extend(f"{tool}: {lookup.error}" for lookup in lookups)
            continue
        matches = [(lookup.connection, user) for lookup in reachable for user in lookup.users
                   if offered.matches(identifier, user)]
        found = matches[0][1] if matches else None
        status = STATUS_VERIFIED if found is not None else STATUS_FAILED
        detail = (f"{label} knows this account" if found is not None
                  else f"the Workspace's connection ({tool}) does not know this account")
        mark_verification(db, row, status=status, detail=detail, via=tool, project_id=project_id, actor_id=actor.id,
                          connections=[ref for ref, _ in matches if ref],
                          display_name=(found or {}).get("display_name"))
        await db.flush()
        return {"status": status, "detail": detail, "via": tool}
    raise LinkedAccountError("needs_configuration", f"This Workspace has no connection that can check a {label} "
                             f"account ({'; '.join(errors)[:400]}).", 409)


async def find_account_by_email(
    db: AsyncSession, spec: Platform, *, email: str, project_id: str, actor: User, execute: ExecuteTool
) -> dict[str, Any]:
    offered = spec.email
    if offered is None:
        raise LinkedAccountError("email_lookup_unsupported", f"A {spec.label} account is not found by email.")
    await _scope_check(db, actor, project_id)
    address = str(email or "").strip()
    if "@" not in address:
        raise LinkedAccountError("invalid_email", offered.invalid)
    lookups = await _lookups(await _context(db, actor, project_id), offered.tool, {"email": address}, execute)
    reachable = [lookup for lookup in lookups if lookup.reachable]
    if not reachable:
        errors = "; ".join(lookup.error for lookup in lookups)[:400]
        raise LinkedAccountError("needs_configuration", offered.unconfigured.format(errors=errors), 409)
    not_single = LinkedAccountError("account_not_found", offered.missing, 404)
    accounts: dict[str, dict[str, Any]] = {}
    for lookup in reachable:
        if len([user for user in lookup.users if user.get("account_id")]) > 1:
            raise not_single
        for user in lookup.users:
            if user.get("account_id"):
                accounts.setdefault(str(user["account_id"]), user)
    if len(accounts) > 1:
        raise LinkedAccountError("account_ambiguous", offered.ambiguous, 409)
    if not accounts:
        raise not_single
    account_id, account = next(iter(accounts.items()))
    connections = [lookup.connection for lookup in reachable if lookup.connection
                   and any(user.get("account_id") == account_id for user in lookup.users)]
    return {"account_id": account_id, "display_name": account.get("display_name"), "via": offered.tool,
            "connections": connections}


__all__ = ["ExecuteTool", "find_account_by_email", "verify_account"]
