"""Literal HTTP calls and FastAPI routes in Python source. Source is parsed, never imported."""

from __future__ import annotations

import ast

from .contract_model import Extraction
from .contract_mounts import Prefixes, python_prefixes
from .contract_python_ast import _Module

__all__ = ["python_contracts"]


def python_contracts(text: str, *, prefixes: Prefixes | None = None) -> Extraction:
    """Raise ValueError when the source cannot be read reliably."""
    if prefixes is None:
        prefixes = python_prefixes({"source.py": text}).get("source.py", {})
    try:
        module = _Module(ast.parse(text))
        evidence, unresolved = [], 0
        for item in (*module.calls(), *module.routes(prefixes)):
            if item is None:
                unresolved += 1
            else:
                evidence.append(item)
    except (SyntaxError, RecursionError) as error:
        raise ValueError("unreadable Python source") from error
    return Extraction(tuple(evidence), unresolved)
