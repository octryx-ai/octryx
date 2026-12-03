"""FastAPI facts of one file: app and router instances, route decorators, include_router calls and the dependencies
(Depends, Security) declared on each. A FastAPI name counts only when the file imports it from fastapi."""

from __future__ import annotations

import ast
from typing import Any

from .calls import chain, chain_text

FASTAPI_MODULES = frozenset({"fastapi", "fastapi.applications", "fastapi.routing", "fastapi.params",
                             "fastapi.param_functions"})
FASTAPI_NAMES = frozenset({"FastAPI", "APIRouter", "Depends", "Security"})
INSTANCE_KINDS = {"FastAPI": "app", "APIRouter": "router"}
GUARD_KINDS = {"Depends": "depends", "Security": "security"}
ROUTE_METHODS = frozenset({"get", "post", "put", "patch", "delete", "head", "options", "trace"})
ANY_ROUTE = "api_route"
ANNOTATED = frozenset({"Annotated", "typing.Annotated", "typing_extensions.Annotated"})
UNKNOWN_METHOD = "UNKNOWN"


def fastapi_names(imports: list[dict[str, Any]]) -> dict[str, str]:
    found: dict[str, str] = {}
    for record in imports:
        if record["scope"] or record["level"] or record["module"] not in FASTAPI_MODULES:
            continue
        if record["name"] is None:
            prefix = record["alias"] or record["module"]
            found.update({f"{prefix}.{name}": name for name in FASTAPI_NAMES})
        elif record["name"] in FASTAPI_NAMES:
            found[record["alias"] or record["name"]] = record["name"]
    return found


def _keyword(call: ast.Call, name: str) -> ast.AST | None:
    return next((item.value for item in call.keywords if item.arg == name), None)


def _guard(node: ast.AST, names: dict[str, str], via: str) -> dict[str, Any] | None:
    kind = GUARD_KINDS.get(names.get(chain_text(node.func) or "", "")) if isinstance(node, ast.Call) else None
    if kind is None:
        return None
    target = node.args[0] if node.args else _keyword(node, "dependency")
    return {"via": via, "kind": kind, "chain": chain_text(target), "text": ast.unparse(node)}


def _declared(node: ast.AST | None, names: dict[str, str], via: str) -> list[dict[str, Any]]:
    if node is None:
        return []
    items = node.elts if isinstance(node, ast.List | ast.Tuple) else [node]
    return [_guard(item, names, via) or {"via": via, "kind": "expression", "chain": None, "text": ast.unparse(item)}
            for item in items]


def _parameter_guards(function: ast.FunctionDef | ast.AsyncFunctionDef, names: dict[str, str]) -> list[dict]:
    arguments = function.args
    found = [_guard(default, names, "parameter") for default in [*arguments.defaults, *arguments.kw_defaults]
             if default is not None]
    for argument in [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]:
        annotation = argument.annotation
        if isinstance(annotation, ast.Subscript) and chain_text(annotation.value) in ANNOTATED \
                and isinstance(annotation.slice, ast.Tuple):
            found += [_guard(item, names, "parameter") for item in annotation.slice.elts[1:]]
    return [guard for guard in found if guard]


def _text_or_none(node: ast.AST | None, default: str | None) -> tuple[str | None, str | None]:
    if node is None:
        return default, None
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value, None
    return None, ast.unparse(node)


def _instance(node: ast.stmt, names: dict[str, str]) -> list[dict[str, Any]]:
    targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
    value = getattr(node, "value", None)
    kind = INSTANCE_KINDS.get(names.get(chain_text(value.func) or "", "")) if isinstance(value, ast.Call) else None
    if kind is None:
        return []
    prefix, prefix_text = _text_or_none(_keyword(value, "prefix"), "")
    guards = _declared(_keyword(value, "dependencies"), names, kind)
    return [{"var": target.id, "kind": kind, "line": node.lineno, "prefix": prefix, "prefix_text": prefix_text,
             "guards": guards} for target in targets if isinstance(target, ast.Name)]


def _include(node: ast.Call, scope: str, names: dict[str, str]) -> dict[str, Any] | None:
    if not (isinstance(node.func, ast.Attribute) and node.func.attr == "include_router"):
        return None
    router = node.args[0] if node.args else _keyword(node, "router")
    prefix, prefix_text = _text_or_none(_keyword(node, "prefix"), "")
    return {"line": node.lineno, "scope": scope, "receiver": chain_text(node.func.value),
            "receiver_text": ast.unparse(node.func.value), "router": chain_text(router),
            "router_text": ast.unparse(router) if router is not None else "", "prefix": prefix,
            "prefix_text": prefix_text, "guards": _declared(_keyword(node, "dependencies"), names, "include")}


def _methods(decorator: ast.Call, verb: str) -> list[str]:
    if verb != ANY_ROUTE:
        return [verb.upper()]
    listed = _keyword(decorator, "methods")
    if listed is None:
        return ["GET"]
    items = listed.elts if isinstance(listed, ast.List | ast.Tuple | ast.Set) else []
    texts = [item.value.upper() for item in items if isinstance(item, ast.Constant) and isinstance(item.value, str)]
    return sorted(set(texts)) if texts and len(texts) == len(items) else [UNKNOWN_METHOD]


def _routes(function: ast.FunctionDef | ast.AsyncFunctionDef, handler: str, receivers: set[str],
            names: dict[str, str]) -> list[dict[str, Any]]:
    found = []
    for decorator in function.decorator_list:
        parts = chain(decorator.func) if isinstance(decorator, ast.Call) else None
        if not (parts and len(parts) == 2 and parts[0] in receivers and parts[1] in ROUTE_METHODS | {ANY_ROUTE}):
            continue
        path, path_text = _text_or_none(decorator.args[0] if decorator.args else _keyword(decorator, "path"), None)
        guards = _declared(_keyword(decorator, "dependencies"), names, "decorator")
        found.append({"handler": handler, "line": function.lineno, "receiver": parts[0],
                      "methods": _methods(decorator, parts[1]), "path": path, "path_text": path_text,
                      "guards": guards + _parameter_guards(function, names)})
    return found


def extract(statements: list[ast.stmt], functions: list[tuple[str, str, ast.AST, bool]],
            imports: list[dict[str, Any]], imported: set[str]) -> dict[str, Any]:
    names = fastapi_names(imports)
    instances = [item for statement in statements for item in _instance(statement, names)] if names else []
    receivers = {item["var"] for item in instances} | imported
    routes = [route for qual, handler, node, top in functions if top
              for route in _routes(node, handler, receivers, names)]
    units = [("", statements), *((qual, node.body) for qual, _handler, node, _top in functions)]
    includes = [found for scope, body in units for statement in body for node in ast.walk(statement)
                if isinstance(node, ast.Call) and (found := _include(node, scope, names))]
    facts = {"instances": instances, "routes": routes, "includes": includes}
    return {key: value for key, value in facts.items() if value}


__all__ = ["extract", "fastapi_names"]
