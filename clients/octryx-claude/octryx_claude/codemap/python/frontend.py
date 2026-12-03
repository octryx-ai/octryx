"""The facts of one Python file from the standard library's ast: symbols, imports, calls and the framework facts.
Every fact depends on the file alone, so an unchanged file's facts can be reused."""

from __future__ import annotations

import ast
from collections.abc import Iterator
from typing import Any

from ..schema import short_hash, symbol_id
from . import calls as python_calls
from . import fastapi, pytest_rules

DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)
BLOCKS = (ast.If, ast.Try, ast.TryStar, ast.With, ast.AsyncWith)
SKIPPED_FIELDS = frozenset({"type_comment", "kind"})
OPAQUE_BASE = "<expression>"


def _norm(node: Any) -> str:
    if isinstance(node, ast.AST):
        fields = [f"{name}={_norm(value)}" for name in node._fields if name not in SKIPPED_FIELDS
                  and (value := getattr(node, name, None)) is not None and value != []]
        return f"{type(node).__name__}({','.join(fields)})"
    if isinstance(node, list):
        return "[" + ",".join(_norm(item) for item in node) + "]"
    return repr(node)


# Empty and absent fields are left out, so a field a newer Python adds with an empty default changes no hash.
def _hash(*nodes: Any, source: str = "") -> str:
    try:
        return short_hash("|".join(_norm(node) for node in nodes))
    except RecursionError:
        segment = ast.get_source_segment(source, nodes[0]) if source and isinstance(nodes[0], ast.AST) else None
        return short_hash("source:" + (segment or repr(nodes[0])))


def _flat(statements: list[ast.stmt]) -> Iterator[ast.stmt]:
    for statement in statements:
        if isinstance(statement, BLOCKS):
            yield from _flat(statement.body)
            yield from _flat(getattr(statement, "orelse", []))
            yield from _flat(getattr(statement, "finalbody", []))
            for handler in getattr(statement, "handlers", []):
                yield from _flat(handler.body)
        else:
            yield statement


def _exported_names(statements: list[ast.stmt]) -> set[str] | None:
    for statement in statements:
        if isinstance(statement, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__"
                                                     for t in statement.targets):
            items = statement.value.elts if isinstance(statement.value, ast.List | ast.Tuple) else []
            return {item.value for item in items if isinstance(item, ast.Constant) and isinstance(item.value, str)}
    return None


def _private(part: str) -> bool:
    return part.startswith("_") and not (part.startswith("__") and part.endswith("__"))


class _Symbols:
    def __init__(self, path: str, source: str, exported: set[str] | None) -> None:
        self.path, self.source, self.exported = path, source, exported
        self.records: list[dict[str, Any]] = []
        self.functions: list[tuple[str, str, ast.AST, bool]] = []
        self.seen: dict[str, int] = {}

    def _id(self, qual: str) -> str:
        count = self.seen[qual] = self.seen.get(qual, 0) + 1
        return symbol_id(self.path, qual if count == 1 else f"{qual}@{count}")

    def _signature(self, node: ast.AST) -> str:
        if isinstance(node, ast.ClassDef):
            return _hash(node.name, node.bases, node.keywords)
        return _hash(node.name, node.args, node.returns)

    def visit(self, statements: list[ast.stmt], prefix: str, in_class: bool) -> None:
        for node in _flat(statements):
            if not isinstance(node, (*DEFS, ast.ClassDef)):
                continue
            qual = f"{prefix}{node.name}"
            parts = qual.split(".")
            exported = not any(_private(part) for part in parts)
            if not prefix and self.exported is not None:
                exported = node.name in self.exported
            kind = "class" if isinstance(node, ast.ClassDef) else "method" if in_class else "function"
            record = {"id": self._id(qual), "path": self.path, "qualname": qual, "name": node.name, "kind": kind,
                      "line": node.lineno, "end_line": node.end_lineno, "exported": exported,
                      "content_hash": _hash(node, source=self.source),
                      "signature_hash": self._signature(node),
                      "decorators": [python_calls.chain_text(item.func if isinstance(item, ast.Call) else item)
                                     or ast.unparse(item) for item in node.decorator_list]}
            self.records.append(record)
            if isinstance(node, ast.ClassDef):
                # A base that is no plain name (Generic[T], a call) stays as a marker the resolver cannot follow.
                record["bases"] = ", ".join(python_calls.chain_text(base) or OPAQUE_BASE for base in node.bases)
                self.visit(node.body, f"{qual}.", True)
            else:
                self.functions.append((qual, record["id"], node, not prefix))


def _import_records(node: ast.Import | ast.ImportFrom, path: str, scope: str) -> list[dict[str, Any]]:
    if isinstance(node, ast.Import):
        return [{"file": path, "line": node.lineno, "scope": scope, "module": item.name, "name": None,
                 "alias": item.asname, "level": 0,
                 "text": f"import {item.name}" + (f" as {item.asname}" if item.asname else "")} for item in node.names]
    base = "." * node.level + (node.module or "")
    return [{"file": path, "line": node.lineno, "scope": scope, "module": node.module or "", "name": item.name,
             "alias": item.asname, "level": node.level,
             "text": f"from {base} import {item.name}" + (f" as {item.asname}" if item.asname else "")}
            for item in node.names]


def _imports(path: str, statements: list[ast.stmt], functions: list[tuple[str, str, ast.AST, bool]]) -> list[dict]:
    units = [("", statements), *((qual, node.body) for qual, _id, node, _top in functions)]
    found = []
    for scope, body in units:
        for statement in body:
            nodes = [statement] if not scope else ast.walk(statement)
            found += [record for node in nodes if isinstance(node, ast.Import | ast.ImportFrom)
                      for record in _import_records(node, path, scope)]
    return found


def _bound(records: list[dict[str, Any]]) -> set[str]:
    return {record["alias"] or (record["module"].split(".")[0] if record["name"] is None else record["name"])
            for record in records if record["name"] != "*"}


def _variables(statements: list[ast.stmt]) -> set[str]:
    return {node.id for statement in statements if not isinstance(statement, ast.Import | ast.ImportFrom)
            for node in ast.walk(statement) if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)}


def _calls(functions: list, imports: list[dict], defined: set[str], variables: set[str],
           test_tree: bool) -> tuple[list, list]:
    module_bound = _bound([record for record in imports if not record["scope"]]) | defined
    calls: list = []
    refs: list = []
    for qual, own_id, node, top in functions:
        bound = module_bound | _bound([record for record in imports if record["scope"] == qual])
        local_id = own_id.partition("#")[2]
        found, referenced = python_calls.extract(node, local_id, is_method=not top, bound=bound, variables=variables,
                                                 with_refs=test_tree)
        calls += found
        refs += referenced
    return calls, refs


# A file nested deeper than the interpreter's stack or too large for memory is recorded, and the build goes on.
def parse_file(path: str, source: bytes, *, test_tree: bool, test_module: bool) -> dict[str, Any]:
    try:
        text = source.decode("utf-8")
        tree = ast.parse(text, filename=path)
        return _facts(path, text, tree, test_tree, test_module)
    except (SyntaxError, ValueError, UnicodeDecodeError):
        return {"parse": "syntax_error"}
    except RecursionError:
        return {"parse": "too_deep"}
    except MemoryError:
        return {"parse": "out_of_memory"}


def _facts(path: str, text: str, tree: ast.Module, test_tree: bool, test_module: bool) -> dict[str, Any]:
    statements = list(_flat(tree.body))
    symbols = _Symbols(path, text, _exported_names(statements))
    symbols.visit(tree.body, "", False)
    imports = _imports(path, statements, symbols.functions)
    defined = {record["name"] for record in symbols.records if "." not in record["qualname"]}
    module_level = [item for item in statements if not isinstance(item, (*DEFS, ast.ClassDef))]
    variables = _variables(module_level) - defined
    routes = fastapi.extract(module_level, symbols.functions, imports,
                             _bound([record for record in imports if not record["scope"]]))
    handlers = {route["handler"] for route in routes.get("routes", [])}
    for record in symbols.records:
        if record["id"] in handlers:
            record["kind"] = "route_handler"
    calls, refs = _calls(symbols.functions, imports, defined, variables, test_tree)
    facts = {"calls": calls, "refs": refs, "names": sorted(variables), "fastapi": routes,
             "tests": pytest_rules.discover(symbols.records, symbols.functions) if test_module else []}
    return {"parse": "ok", "symbols": symbols.records, "imports": imports,
            "facts": {key: value for key, value in facts.items() if value}}


__all__ = ["OPAQUE_BASE", "parse_file"]
