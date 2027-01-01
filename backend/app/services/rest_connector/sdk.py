"""Bind an SDK definition to the reviewed package version. Configured permissions can only narrow it."""

from fastapi import HTTPException

from app.connector_registry import packages

from .common import write_capability


def binding(key, payload):
    if "connector_version" not in payload:
        return {"source_kind": "manual"}
    package = packages().get(key)
    if (not package or package.version != payload["connector_version"] or not package.routes
            or payload.get("operations") != package.definition()["operations"] or payload.get("is_active")):
        raise HTTPException(422, "Expected the installed connector's disabled operation template")
    return {"source_kind": "sdk", "spec_version": package.version}


def allowed(definition, operation, *, mcp=False):
    if definition.source_kind != "sdk":
        return True
    package = packages().get(definition.key)
    if not package or package.version != definition.spec_version:
        return False
    route = package.routes.get(operation.op_key)
    return bool(
        route and (not mcp or route.mcp)
        and operation.method == route.method and operation.path == route.path
        and (not operation.llm_name or operation.llm_name == route.key)
        and (write_capability(operation) is None) == (route.method == "GET")
    )
