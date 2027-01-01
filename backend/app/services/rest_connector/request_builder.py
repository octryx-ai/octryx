"""Bind an authorized REST operation to the permitted target and arguments."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx

from ...models import RestApiDefinition, RestApiOperation
from .auth import reserved_names
from .authorization import AppliedScope, with_body_scope
from .openapi_reader import FORBIDDEN_HEADERS
from .pagination import CursorError, open_url_cursor
from .schema import BODY_PARAM, declared_parameters


class CallRefusedError(Exception):
    def __init__(self, category: str, message: str, *, http_status: int | None = None) -> None:
        super().__init__(message)
        self.category = category
        self.http_status = http_status


def _path(template: str, values: dict[str, Any], declared: dict[str, Any]) -> str:
    path = str(template or "")
    for name, param in declared.items():
        if param["in"] != "path":
            continue
        if name not in values:
            raise CallRefusedError("invalid_arguments", f"Missing required parameters: {name}")
        text = str(values[name])
        if text in {"", ".", ".."}:
            raise CallRefusedError("invalid_arguments", f"Invalid values for: {name}")
        path = path.replace("{" + param["wire"] + "}", quote(text, safe=""))
    return path if path.startswith("/") else f"/{path}"


def build_request(
    client: httpx.AsyncClient, *, definition: RestApiDefinition, operation: RestApiOperation, base_url: str,
    arguments: dict[str, Any], scope: AppliedScope, auth_headers: dict[str, str], auth_query: dict[str, str],
    pagination: dict[str, Any], cursor: str | None, extra_headers: dict[str, str] | None = None,
) -> tuple[httpx.Request, int]:
    declared = declared_parameters(operation)
    values = {name: param["fixed"] for name, param in declared.items() if param["fixed"] is not None}
    values.update({name: value for name, value in arguments.items() if name != BODY_PARAM})
    values.update(scope.params)  # last: the scope always holds
    reserved = reserved_names(definition.auth or {})
    query: dict[str, Any] = {}
    headers: dict[str, str] = {"Accept": "application/json"}
    for name, param in declared.items():
        wire = param["wire"]
        if name not in values or wire.lower() in reserved:
            continue
        if param["in"] == "query":
            value = values[name]
            query[wire] = ",".join(str(item) for item in value) if isinstance(value, list) and not param["explode"] \
                else value
        elif param["in"] == "header" and wire.lower() not in FORBIDDEN_HEADERS:
            headers[wire] = str(values[name])
    url = base_url.rstrip("/") + _path(operation.path, values, declared)
    offset = 0
    kind = pagination["type"]
    if cursor and kind in {"next_url", "link_header"}:
        try:
            url = open_url_cursor(cursor, operation.id, base_url)
        except CursorError as refused:
            raise CallRefusedError("invalid_cursor", str(refused)) from None
        # The next URL carries the API's own query; only the scope's query values are set again on it.
        query = {declared[name]["wire"]: value for name, value in scope.params.items()
                 if declared.get(name, {}).get("in") == "query"}
    elif cursor and kind == "cursor":
        query[pagination["cursor_param"]] = cursor
    elif kind == "offset":
        if cursor:
            if not str(cursor).isdigit():
                raise CallRefusedError("invalid_cursor", "The cursor is not one this operation returned.")
            offset = int(cursor)
        query[pagination["offset_param"]] = offset
        query.setdefault(pagination["limit_param"], pagination["page_size"])
    query.update(auth_query)
    headers.update(auth_headers)
    headers.update(extra_headers or {})
    if httpx.URL(url).host != httpx.URL(base_url).host:
        raise CallRefusedError("host_changed", "The call would leave the connection's host; it was not sent.")
    body = arguments.get(BODY_PARAM)
    if scope.body:
        body = with_body_scope(body, scope.body)  # last: the grant's body fields always hold
    # Merged, not replaced: a followed next URL keeps the API's own query (httpx 0.28 ``params=`` replaces it).
    target = httpx.URL(url).copy_merge_params(query) if query else httpx.URL(url)
    request = client.build_request(operation.method.upper(), target, headers=headers,
                                   json=body if body is not None else None)
    return request, offset
