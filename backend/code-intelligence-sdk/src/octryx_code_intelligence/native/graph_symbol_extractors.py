"""Symbol nodes for Python, JavaScript, TypeScript and Java sources."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .graph_primitives import (
    line_number_for_offset,
    mask_source,
    script_signature,
    symbol_id,
    symbol_node,
)
from .graph_script_callbacks import script_callbacks
from .outline import python_outline
from .outline_java import java_outline


def extract_python_symbols(*, relative_path: str, text: str) -> list[dict[str, Any]]:
    outlines = python_outline(Path(relative_path), text)
    by_parent: dict[tuple[tuple[str, ...], str], str] = {}
    symbols: list[dict[str, Any]] = []
    for item in outlines:
        parents = tuple(str(part) for part in item.get("parents") or [])
        name = str(item.get("name") or "")
        qualified = ".".join([*parents, name]) if parents else name
        node_id = symbol_id(relative_path, qualified, int(item.get("line") or 1))
        by_parent[(parents, name)] = node_id
        parent_id = by_parent.get((parents[:-1], parents[-1])) if parents else ""
        symbols.append(
            symbol_node(
                relative_path=relative_path,
                language="python",
                symbol_id=node_id,
                name=name,
                qualified_name=qualified,
                kind=str(item.get("kind") or "symbol"),
                line=int(item.get("line") or 1),
                end_line=int(item.get("end_line") or item.get("line") or 1),
                signature=str(item.get("signature") or name),
                backend="python_ast",
                parent_id=parent_id or "",
            )
        )
    return symbols


def _script_end(lines: list[str], start: int) -> int:
    # Delimit ordinary brace bodies, ignoring masked strings and comments.
    depth = 0
    for number in range(start, min(len(lines), start + 5000) + 1):
        line = lines[number - 1]
        if number == start and "{" not in line:
            return start
        depth += line.count("{") - line.count("}")
        if depth <= 0:
            return number
    return start


def extract_script_symbols(*, relative_path: str, language: str, text: str) -> list[dict[str, Any]]:
    symbols: list[dict[str, Any]] = []
    patterns = [
        ("class", re.compile(r"\bclass\s+([A-Za-z_$][A-Za-z0-9_$]*)")),
        ("function", re.compile(r"\b(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*\(")),
        ("function", re.compile(r"\b(?:export\s+)?const\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*(?:async\s*)?\(")),
        (
            "function",
            re.compile(
                r"\b(?:export\s+)?const\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*"
                r"(?:async\s*)?[A-Za-z_$][A-Za-z0-9_$]*\s*=>"
            ),
        ),
    ]
    lines = mask_source(text).splitlines()
    for line_no, line in enumerate(lines, start=1):
        for kind, pattern in patterns:
            match = pattern.search(line)
            if not match:
                continue
            name = match.group(1)
            symbols.append(
                symbol_node(
                    relative_path=relative_path,
                    language=language,
                    symbol_id=symbol_id(relative_path, name, line_no),
                    name=name,
                    qualified_name=name,
                    kind=kind,
                    line=line_no,
                    end_line=_script_end(lines, line_no),
                    signature=script_signature(line),
                    backend="script_regex",
                )
            )
            break
    for callback in script_callbacks(text):
        symbols.append(
            symbol_node(
                relative_path=relative_path,
                language=language,
                symbol_id=callback.key(relative_path),
                name=callback.name,
                qualified_name=callback.name,
                kind="function",
                line=callback.start,
                end_line=callback.end,
                signature=script_signature(lines[callback.start - 1]),
                backend="script_callback",
            )
        )
    return symbols


def extract_java_symbols(*, relative_path: str, text: str) -> list[dict[str, Any]]:
    outlines = java_outline(Path(relative_path), text)
    symbols: list[dict[str, Any]] = []
    package_match = re.search(r"^\s*package\s+([A-Za-z0-9_.]+)\s*;", text, flags=re.MULTILINE)
    if package_match:
        package_name = package_match.group(1)
        package_line = line_number_for_offset(text, package_match.start())
        symbols.append(
            symbol_node(
                relative_path=relative_path,
                language="java",
                symbol_id=symbol_id(relative_path, package_name, package_line),
                name=package_name,
                qualified_name=package_name,
                kind="package",
                line=package_line,
                end_line=package_line,
                signature=f"package {package_name}",
                backend="java_package_regex",
            )
        )
    for item in outlines:
        parents = [str(part) for part in item.get("parents") or []]
        name = str(item.get("name") or "")
        qualified = ".".join([*parents, name]) if parents else name
        line = int(item.get("line") or 1)
        symbols.append(
            symbol_node(
                relative_path=relative_path,
                language="java",
                symbol_id=symbol_id(relative_path, qualified, line),
                name=name,
                qualified_name=qualified,
                kind=str(item.get("kind") or "symbol"),
                line=line,
                end_line=int(item.get("end_line") or line),
                signature=str(item.get("signature") or name),
                backend=str(item.get("backend") or "java_parser"),
            )
        )
    return symbols
