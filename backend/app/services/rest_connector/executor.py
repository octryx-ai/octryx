"""Running one ``rest__`` tool call: authorize, scope, authenticate, send, shape, audit."""

from __future__ import annotations

from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import RestApiDefinition, RestApiOperation
from ..error_facts import error_text
from ..outbound_egress import EgressRefusedError
from ..tool_call_approval_ref import approval_ref_for
from . import odata
from .auth import AuthConfigError, apply_auth
from .authorization import (
    AppliedScope,
    NotGrantedError,
    ScopeError,
    caller_roles,
    matching_grants,
    resolve_scope,
)
from .authorization import scope_choices as grant_scope_choices
from .common import retry_allowed, tool_name_for, write_capability
from .connections import connection_for_call, resolved_config
from .csrf import CsrfFetchError, csrf_for, fetch_token, session_values, token_required
from .http_call import RedirectRefusedError, response_json, rest_client, send
from .operation_lookup import find_operation
from .pagination import next_cursor
from .request_builder import CallRefusedError, build_request
from .response import ScopeFilterError, shape_body
from .runs import fail_run, run_payload, start_run, succeed_run
from .schema import (
    ArgumentError,
    build_parameters_schema,
    check_arguments,
    cursor_param_name,
    declared_parameters,
)
from .sdk import allowed as sdk_allowed

MAX_ERROR_EXCERPT = 500



def _workspace_id(context: Any) -> str | None:
    from ..mcp_workspace_context import workspace_id_for_context

    return workspace_id_for_context(context) or None


def _redact(text: str, secrets: list[str]) -> str:
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[redacted]")
    return text


async def _caller_grants(db: AsyncSession, operation: RestApiOperation, context: Any,
                         workspace_id: str | None) -> list[Any]:
    return matching_grants(operation, await caller_roles(db, context, workspace_id), workspace_id)


def _refused_scope(operation: RestApiOperation, grants: list[Any], arguments: dict[str, Any]) -> dict[str, Any]:
    scoped = sorted({name for grant in grants for name in grant.scope})
    return {"refused": True,
            "requested": {name: arguments[name] for name in scoped if name in arguments},
            "allowed": [{"role": grant.role, "params": dict(grant.scope), "result_filter": grant.result_filter}
                        for grant in grants if grant.scoped]}


def check_write_class(definition: RestApiDefinition, operation: RestApiOperation, context: Any) -> None:
    from app.tool_contracts.rest_tool_classes import remember_rest_tool

    from ..run_capability.chat_writes import chat_connector_write_permitted
    from ..run_capability.classes import capability_covers, enforced_run_capability_class

    required = write_capability(operation)
    tool_name = tool_name_for(definition.key, operation.llm_name or operation.op_key)
    remember_rest_tool(tool_name, required)
    if required is None:
        return
    run_class = enforced_run_capability_class(context)
    if run_class is None or capability_covers(run_class, required):
        return
    if chat_connector_write_permitted(tool_name, context):
        return  # a chat write: admitted by the person's write plan at the gate
    raise CallRefusedError("capability_exceeded", f"This run is '{run_class}'; this operation writes and needs "
                                                  f"'{required}'. Only a workflow declaring '{required}' may call it.")


async def _authorize(db: AsyncSession, operation: RestApiOperation, context: Any, workspace_id: str | None,
                     arguments: dict[str, Any]) -> tuple[AppliedScope, list[Any]]:
    grants = matching_grants(operation, await caller_roles(db, context, workspace_id), workspace_id)
    try:
        return resolve_scope(grants, arguments), grants
    except NotGrantedError as refused:
        raise CallRefusedError("not_granted", str(refused)) from None
    except ScopeError as refused:
        raise CallRefusedError("scope_violation", str(refused)) from None


def _checked_arguments(operation: RestApiOperation, grants: list[Any], scope: AppliedScope,
                       arguments: dict[str, Any], pagination: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    schema = build_parameters_schema(operation, scope_choices=grant_scope_choices(grants),
                                     paginated=pagination["type"] != "none")
    # A scoped value the model repeated (it fits the scope, step 2) is not a free parameter of this caller.
    candidate = {name: value for name, value in arguments.items()
                 if not (name in scope.params and name not in schema["properties"])}
    try:
        checked = check_arguments(schema, candidate)
    except ArgumentError as refused:
        raise CallRefusedError("invalid_arguments", str(refused)) from None
    cursor = checked.pop(cursor_param_name(declared_parameters(operation)), None) if pagination["type"] != "none" \
        else None
    return checked, cursor


async def _csrf_token(client: httpx.AsyncClient, csrf: dict[str, Any], *, base_url: str, auth: Any,
                      timeout: float, secrets: list[str]) -> dict[str, str]:
    try:
        token = await fetch_token(client, base_url=base_url, csrf=csrf, auth_headers=auth.headers,
                                  auth_query=auth.query, timeout=timeout)
    except CsrfFetchError as refused:
        raise CallRefusedError("csrf_fetch_failed", str(refused)) from None
    secrets.extend(session_values(client, token))
    return {csrf["header"]: token}


async def _send_call(client: httpx.AsyncClient, build: Any, *, definition: RestApiDefinition,
                     operation: RestApiOperation, base_url: str, auth: Any, timeout: float, secrets: list[str]
                     ) -> tuple[httpx.Response, int, int]:
    csrf = csrf_for(definition.auth, operation.method)
    extra = await _csrf_token(client, csrf, base_url=base_url, auth=auth, timeout=timeout, secrets=secrets) \
        if csrf else {}
    request, offset = build(extra)
    rules = {"timeout": timeout, "retryable": retry_allowed(operation),
             "writes": write_capability(operation) is not None}
    response, retries = await send(client, request, **rules)
    if csrf and token_required(response, csrf):
        await response.aclose()
        extra = await _csrf_token(client, csrf, base_url=base_url, auth=auth, timeout=timeout, secrets=secrets)
        request, offset = build(extra)
        response, more = await send(client, request, **rules)
        retries += 1 + more
    return response, retries, offset


async def _call(db: AsyncSession, *, definition: RestApiDefinition, operation: RestApiOperation, context: Any,
                workspace_id: str | None, arguments: dict[str, Any], run: Any, secrets: list[str]) -> dict[str, Any]:
    check_write_class(definition, operation, context)
    try:
        scope, grants = await _authorize(db, operation, context, workspace_id, arguments)
    except CallRefusedError as refused:
        if refused.category == "scope_violation":
            # What was asked and what the caller's grants allow, so the audit shows why (never an empty scope).
            run.scope_json = _refused_scope(operation, await _caller_grants(db, operation, context, workspace_id),
                                            arguments)
        raise
    run.scope_json = scope.audit()
    records_path, pagination, _source = odata.effective_response(definition, operation)
    checked, cursor = _checked_arguments(operation, grants, scope, arguments, pagination)
    connection = await connection_for_call(db, definition.id, workspace_id)
    if connection is None:
        raise CallRefusedError("no_connection", "This API has no active connection for this Workspace or the "
                                                "platform. A platform admin can add one (Connections › REST APIs).")
    run.connection_id = connection.id
    config = await resolved_config(db, connection)
    timeout = float(definition.timeout_seconds or 30)
    checkpoint = db.info.get("rest_call_checkpoint")
    if checkpoint:
        await checkpoint(db, "prepared")
    async with rest_client(timeout) as client:
        try:
            auth = await apply_auth(client, connection_id=connection.id, auth=dict(definition.auth or {}),
                                    config=config)
        except AuthConfigError as refused:
            raise CallRefusedError("auth_config", str(refused)) from None
        secrets.extend(auth.secret_values())

        def build(extra_headers: dict[str, str]) -> tuple[httpx.Request, int]:
            try:
                return build_request(client, definition=definition, operation=operation, base_url=connection.base_url,
                                arguments=checked, scope=scope, auth_headers=auth.headers, auth_query=auth.query,
                                pagination=pagination, cursor=cursor, extra_headers=extra_headers)
            except ScopeError as refused:
                raise CallRefusedError("scope_violation", str(refused)) from None

        build({})  # refuses a call outside the scope before any request, the CSRF fetch included
        if checkpoint:
            await checkpoint(db, "sending")
        response, retries, offset = await _send_call(client, build, definition=definition, operation=operation,
                                                     base_url=connection.base_url, auth=auth, timeout=timeout,
                                                     secrets=secrets)
    if checkpoint:
        await checkpoint(db, "answered", response.status_code)
    return await _finish_call(db, run, response, definition, operation, records_path, scope, pagination,
                              offset, retries, secrets)


async def _finish_call(db, run, response, definition, operation, records_path, scope, pagination,
                       offset, retries, secrets):
    body = response_json(response)
    if response.status_code >= 400:
        excerpt = _redact(str(body or "")[:MAX_ERROR_EXCERPT], secrets)
        raise CallRefusedError("http_error", f"The API answered HTTP {response.status_code}. {excerpt}".strip(),
                               http_status=response.status_code)
    writes = write_capability(operation) is not None
    # The empty answer of an accepted write has nothing to withhold.
    result_filter = None if writes and body in (None, "") else scope.result_filter
    try:
        shaped, kept, dropped = shape_body(body, records_path=records_path, result_filter=result_filter,
                                           response_select=list(operation.response_select or []))
    except ScopeFilterError as refused:
        if writes:
            raise CallRefusedError("request_failed", f"The API accepted the write (HTTP {response.status_code}), but "
                                   "its answer could not be checked against the result filter. Check the target "
                                   "before sending it again.", http_status=response.status_code) from None
        raise CallRefusedError("scope_filter_unavailable", str(refused), http_status=response.status_code) from None
    cursor_out = next_cursor(pagination, body=body, response=response, operation_id=operation.id, offset=offset,
                             record_count=kept + dropped) if pagination["type"] != "none" else None
    await succeed_run(db, run, http_status=response.status_code, record_count=kept, dropped_count=dropped)
    return {
        "api": definition.name,
        "operation": operation.llm_name or operation.op_key,
        "writes": writes,
        "status_code": response.status_code,
        "data": shaped,
        "record_count": kept,
        "dropped_out_of_scope": dropped,
        "next_cursor": cursor_out,
        "scope": {"params": dict(scope.params), "result_filter": scope.result_filter},
        "retries": retries,
        "run": run_payload(run),
    }


async def execute_rest_tool(tool_name: str, params: dict[str, Any] | None, context: Any) -> dict[str, Any]:
    db = getattr(context, "db", None)
    if db is None:
        return {"error": "REST API tools require an active platform database session."}
    found = await find_operation(db, tool_name)
    if found is None:
        return {"error": f"Unknown REST API tool: {tool_name}"}
    definition, operation = found
    return await run_operation(db, definition=definition, operation=operation, tool_name=tool_name, params=params,
                               context=context)


async def run_operation(db: AsyncSession, *, definition: RestApiDefinition, operation: RestApiOperation,
                        tool_name: str, params: dict[str, Any] | None, context: Any) -> dict[str, Any]:
    workspace_id = _workspace_id(context)
    arguments = dict(params or {})
    run = await start_run(db, definition=definition, operation=operation, tool_name=tool_name, context=context,
                          workspace_id=workspace_id, arguments=arguments,
                          admitted_by=approval_ref_for(context, tool_name, arguments))
    secrets: list[str] = []
    try:
        if not sdk_allowed(definition, operation):
            raise CallRefusedError("not_granted", "Connector operation unavailable or changed")
        return await _call(db, definition=definition, operation=operation, context=context,
                           workspace_id=workspace_id, arguments=arguments, run=run, secrets=secrets)
    except CallRefusedError as refused:
        message = _redact(str(refused), secrets)
        await fail_run(db, run, category=refused.category, message=message, http_status=refused.http_status,
                       secrets=secrets)
        # The answered status tells a caller whether the target refused the call; without one nothing is known.
        answered = {} if refused.http_status is None else {"status_code": refused.http_status}
        return {"error": message, "code": refused.category, "run": run_payload(run), **answered}
    except EgressRefusedError as refused:
        # The reason is a fixed word (``private_address_not_allowlisted``); the host is never named.
        message = f"The egress policy refused the target ({refused.reason}). A platform admin can add an on-prem " \
                  "host to the private-host allowlist of the connection type 'custom_rest'."
        await fail_run(db, run, category="egress_refused", message=message)
        return {"error": message, "code": "egress_refused", "run": run_payload(run)}
    except (RedirectRefusedError, httpx.HTTPError, ValueError, OSError) as exc:
        # Transport errors can name hosts or URLs with a query key: only the fixed code and class name are kept.
        failure = error_text("rest_call_failed", exc)
        await fail_run(db, run, category="request_failed", message=failure)
        hint = "" if write_capability(operation) is None else \
            " The write may have been carried out: check the target before sending it again."
        return {"error": f"The REST call failed. {failure}{hint}", "code": "request_failed", "run": run_payload(run)}


__all__ = ["CallRefusedError", "check_write_class", "execute_rest_tool", "find_operation", "run_operation"]
