"""Call extractors (Python AST and per-language regex) for the native Code Graph."""

from __future__ import annotations

import ast
import re
from typing import Any

from .graph_primitives import CALL_KEYWORDS, file_id, mask_source
from .graph_python_scopes import call_span
from .graph_script_callbacks import script_callbacks

_PREFIX_CHARS = 200
_CALL = re.compile(r"(?<![\w$])([A-Za-z_$][\w$]*)\s*\(")
_CONSTRUCTOR_PREFIX = re.compile(r"\bnew\s+(?:[\w$]+\s*\.\s*)*$")
_RECEIVER = re.compile(r"(?<![\w$.)\]])([A-Za-z_$][\w$]*(?:\s*\??\.\s*[A-Za-z_$][\w$]*)*)\s*\??\.$")
_PARAMETERS = re.compile(r"\(([^()]*)\)\s*(?::[^=({;]+)?(?:=>|\{)")
_BODY = re.compile(r"[^()]*\)\s*\{")
_EXPRESSION_WORDS = frozenset(
    "assert await case default delete do else extends in instanceof new of return throw typeof void yield".split()
)


def _extract_python_calls(
    *, relative_path: str, text: str, symbol_by_id: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    try:
        tree = ast.parse(text, filename=relative_path)
    except SyntaxError:
        return []
    symbol_ranges = _symbol_ranges(symbol_by_id, relative_path)
    calls: list[dict[str, Any]] = []

    class Visitor(ast.NodeVisitor):
        def visit_Call(self, node: ast.Call) -> Any:
            source = _source_symbol_for_line(symbol_ranges, int(getattr(node, "lineno", 0) or 0))
            target = _python_call_name(node.func)
            if not target:
                source, target = source or file_id(relative_path), "<dynamic>"
            if source and target and target not in CALL_KEYWORDS:
                calls.append(
                    {
                        "source": source,
                        "target": target,
                        "line": int(getattr(node, "lineno", 0) or 0),
                        "extractor": "python_ast",
                        "span": call_span(node),
                    }
                )
            self.generic_visit(node)

    Visitor().visit(tree)
    return calls


def _extract_regex_calls(
    *, relative_path: str, text: str, symbol_by_id: dict[str, dict[str, Any]], language: str
) -> list[dict[str, Any]]:
    symbol_ranges = _symbol_ranges(symbol_by_id, relative_path)
    calls: list[dict[str, Any]] = []
    callbacks = {
        node_id for _, _, node_id in symbol_ranges if symbol_by_id[node_id].get("backend") == "script_callback"
    }
    if callbacks:
        for callback in script_callbacks(text):
            for target, line, shadowed in callback.calls:
                calls.append(
                    {
                        "source": callback.key(relative_path),
                        "target": target,
                        "line": line,
                        "extractor": "script_callback",
                        "receiver": (),
                        "constructor": False,
                        "shadowed": shadowed,
                    }
                )
    previous = ""
    for line_no, line in enumerate(mask_source(text).splitlines(), start=1):
        continues_receiver = previous.endswith(".")
        previous = line.rstrip() or previous
        source = _source_symbol_for_line(symbol_ranges, line_no)
        if not source or source in callbacks:
            continue
        parameters = _parameter_names(line)
        for match in _CALL.finditer(line):
            target = match.group(1)
            prefix = line[max(0, match.start() - _PREFIX_CHARS) : match.start()]
            constructor = bool(_CONSTRUCTOR_PREFIX.search(prefix))
            if target in CALL_KEYWORDS or _is_declaration(line, match, prefix, language, constructor):
                continue
            receiver = None if continues_receiver and not prefix.strip() else _receiver(prefix)
            calls.append(
                {
                    "source": source,
                    "target": target,
                    "line": line_no,
                    "extractor": f"{language}_regex",
                    "receiver": receiver,
                    "constructor": constructor,
                    "shadowed": (receiver[0] if receiver else target) in parameters,
                }
            )
    return calls


def _parameter_names(line: str) -> set[str]:
    names = set(re.findall(r"([A-Za-z_$][\w$]*)\s*=>", line))
    for parameters in _PARAMETERS.findall(line):
        names.update(re.findall(r"[A-Za-z_$][\w$]*", parameters))
    return names


# Two adjacent names, or an argument list followed by a body, declare a function instead of calling it.
def _is_declaration(line: str, match: re.Match[str], prefix: str, language: str, constructor: bool) -> bool:
    if constructor:
        return False
    word = re.search(r"([A-Za-z_$][\w$]*)\s+$", prefix)
    if word:
        return word.group(1) not in _EXPRESSION_WORDS
    if re.search(r"\bfunction\s*\*\s*$", prefix) or _BODY.match(line, match.end()):
        return True
    return language == "java" and bool(re.search(r"(?:[\w>?\]]>|\])\s+$", prefix))


# Empty for an unqualified call, None when the receiver is an expression that cannot be named.
def _receiver(prefix: str) -> tuple[str, ...] | None:
    stripped = prefix.rstrip()
    if stripped.endswith("...") or not stripped.endswith((".", "#")):
        return ()
    match = _RECEIVER.search(stripped)
    return tuple(re.split(r"\s*\??\.\s*", match.group(1))) if match else None


def _symbol_ranges(symbol_by_id: dict[str, dict[str, Any]], relative_path: str) -> list[tuple[int, int, str]]:
    rows = []
    for symbol in symbol_by_id.values():
        if str(symbol.get("path") or "") != relative_path:
            continue
        start = int(symbol.get("line") or 0)
        end = int(symbol.get("line_end") or start or 0)
        rows.append((start, max(start, end), str(symbol.get("id") or "")))
    return sorted(rows, key=lambda item: (item[1] - item[0], item[0]))


def _source_symbol_for_line(ranges: list[tuple[int, int, str]], line: int) -> str:
    for start, end, node_id in ranges:
        if start <= line <= end:
            return node_id
    return ""


def _python_call_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""
