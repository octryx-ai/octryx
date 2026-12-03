"""The calls and references of one Python function the map keeps: those the import table, the file's definitions or a
repository-wide name lookup can name. A receiver of unknown type (a local, an attribute) is never matched by name."""

from __future__ import annotations

import ast
import builtins

BUILTINS = frozenset(dir(builtins))
DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)
RECEIVERS = frozenset({"self", "cls"})


def chain(node: ast.AST | None) -> list[str] | None:
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    parts.append(node.id)
    return parts[::-1]


def chain_text(node: ast.AST | None) -> str | None:
    parts = chain(node)
    return ".".join(parts) if parts else None


def _locals(function: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    names: set[str] = set()
    declared: set[str] = set()
    for node in ast.walk(function):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store | ast.Del):
            names.add(node.id)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, (*DEFS, ast.ClassDef)) and node is not function:
            names.add(node.name)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            names.add(node.name)
        elif isinstance(node, ast.Global | ast.Nonlocal):
            declared.update(node.names)
    return names - declared


def _receiver(function: ast.FunctionDef | ast.AsyncFunctionDef, is_method: bool) -> str | None:
    arguments = [*function.args.posonlyargs, *function.args.args]
    if is_method and arguments and arguments[0].arg in RECEIVERS:
        return arguments[0].arg
    return None


def _call_kept(parts: list[str], local: set[str], receiver: str | None, bound: set[str], variables: set[str]) -> bool:
    root = parts[0]
    if receiver is not None and root == receiver:
        return len(parts) == 2
    if root in local:
        return False
    if root in bound:
        return True
    return len(parts) == 1 and root not in variables and root not in BUILTINS


def _inner(node: ast.AST, skipped: set[int]) -> None:
    while isinstance(node, ast.Attribute):
        node = node.value
        skipped.add(id(node))


def extract(function: ast.FunctionDef | ast.AsyncFunctionDef, qual: str, *, is_method: bool, bound: set[str],
            variables: set[str], with_refs: bool) -> tuple[list[dict], list[dict]]:
    local = _locals(function)
    receiver = _receiver(function, is_method)
    calls: set[tuple[str, int, str]] = set()
    refs: set[tuple[str, int, str]] = set()
    skipped: set[int] = set()
    for statement in function.body:
        for node in ast.walk(statement):
            if isinstance(node, ast.Call):
                parts = chain(node.func)
                skipped.add(id(node.func))
                _inner(node.func, skipped)
                if parts and _call_kept(parts, local, receiver, bound, variables):
                    calls.add((qual, node.lineno, ".".join(parts)))
            elif with_refs and isinstance(node, ast.Name | ast.Attribute) and id(node) not in skipped:
                _inner(node, skipped)
                parts = chain(node)
                if parts and isinstance(node.ctx, ast.Load) and parts[0] in bound and parts[0] not in local:
                    refs.add((qual, node.lineno, ".".join(parts)))
    return ([{"caller": caller, "line": line, "text": text} for caller, line, text in sorted(calls)],
            [{"caller": caller, "line": line, "text": text} for caller, line, text in sorted(refs)])


__all__ = ["BUILTINS", "chain", "chain_text", "extract"]
