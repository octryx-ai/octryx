"""Source locations for imports. Never evaluate a module name or execute repository code."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from typing import NamedTuple

from .graph_primitives import mask_source


class Site(NamedTuple):
    target: str
    line: int
    candidate: bool = False
    optional: bool = False


def _python(text: str) -> Iterator[Site]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        yield Site("", 0)
        return
    loaders = {"__import__"}
    for node in tree.body:
        if isinstance(node, ast.Import):
            for item in node.names:
                if item.name == "importlib":
                    loaders.add((item.asname or item.name) + ".import_module")
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module == "importlib":
            loaders.update(item.asname or item.name for item in node.names if item.name == "import_module")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                yield Site(item.name, item.lineno)
        elif isinstance(node, ast.ImportFrom):
            base = "." * node.level + (node.module or "")
            yield Site(base, node.lineno)
            for item in node.names:
                # A package attribute can also name a sibling module. It need not be a module at all.
                if item.name != "*":
                    yield Site(base + ("." if node.module else "") + item.name, item.lineno, True, True)
        elif isinstance(node, ast.Call):
            func = node.func
            name = func.id if isinstance(func, ast.Name) else ""
            if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
                name = f"{func.value.id}.{func.attr}"
            if name in loaders:
                arg = node.args[0] if node.args else None
                value = arg.value if isinstance(arg, ast.Constant) else None
                # Relative dynamic loads depend on the package argument, not necessarily this file.
                target = value if isinstance(value, str) and re.fullmatch(r"\w+(?:\.\w+)*", value) else ""
                yield Site(target, node.lineno, True)


_SCRIPT = re.compile(r"(?<![\w$.])(?:(import|require)\s*\(|(from|import)\b)")
_LITERAL = re.compile(r"""\s*(["'])([^"'\\\r\n]+)\1""")


def _script(text: str) -> Iterator[Site]:
    # Keep offsets while excluding comments, string examples and template text.
    code = re.sub(r"`[^`]*`", lambda m: " " * len(m[0]), mask_source(text))
    previous, line = 0, 1
    for match in _SCRIPT.finditer(code):
        line += text.count("\n", previous, match.start())
        previous = match.start()
        literal = _LITERAL.match(text, match.end())
        if match[1]:
            if not literal or not re.compile(r"\s*\)").match(text, literal.end()):
                yield Site("", line, True)
                continue
        if literal:
            yield Site(literal[2], line, match[1] == "import")


_JAVA_NAME = r"[^\W\d][\w$]*|\$[\w$]*"
_JAVA_PATH = rf"(?:{_JAVA_NAME})(?:\s*\.\s*(?:{_JAVA_NAME}))*"
_JAVA_IMPORT = re.compile(rf"\bimport\s+(static\s+)?({_JAVA_PATH}(?:\s*\.\s*\*)?)\s*;")
_JAVA_PACKAGE = re.compile(rf"\bpackage\s+({_JAVA_PATH})\s*;")
_JAVA_TYPE = re.compile(rf"(?<![\w$.])(?:class|interface|enum|record)\s+({_JAVA_NAME})|[{{}}]")


def java_types(text: str) -> Iterator[str]:
    source = mask_source(text)
    package = _JAVA_PACKAGE.search(source)
    if not package:
        return  # Types in the unnamed package cannot be imported.
    prefix = "".join(package[1].split())
    depth = 0
    for match in _JAVA_TYPE.finditer(source):
        if match[0] == "{":
            depth += 1
        elif match[0] == "}":
            depth -= 1
        elif depth == 0:
            yield f"{prefix}.{match[1]}"


def _java(text: str) -> Iterator[Site]:
    previous, line = 0, 1
    for match in _JAVA_IMPORT.finditer(mask_source(text)):
        line += text.count("\n", previous, match.start())
        previous = match.start()
        name = "".join(match[2].split())
        # A static import always depends on its declaring type, even for an on-demand member import.
        yield Site(name.rpartition(".")[0] if match[1] else name, line)


def import_sites(text: str, language: str) -> Iterator[Site]:
    if language == "python":
        yield from _python(text)
    elif language in {"typescript", "javascript"}:
        yield from _script(text)
    elif language == "java":
        yield from _java(text)
