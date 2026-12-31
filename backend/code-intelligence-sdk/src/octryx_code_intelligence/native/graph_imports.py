"""Import parsing and module resolution for native Code Graph extraction."""

from __future__ import annotations

import posixpath
import sys
from pathlib import Path, PurePosixPath
from typing import Any

from .graph_symbol_table import ModuleIndex
from .import_sites import import_sites, java_types


def extract_import_targets(text: str, *, language: str) -> list[str]:
    return [site.target for site in import_sites(text, language) if site.target]


def resolve_import_target(
    target: str,
    *,
    language: str,
    module_index: dict[str, str],
    source_path: str = "",
    python_index: ModuleIndex | None = None,
) -> str:
    target = target.strip()
    if not target:
        return ""
    if language == "java":
        return module_index.get(f"java:{target}", "")
    if language == "python":
        index = python_index or ModuleIndex(set(module_index.values()), suffixes=(".py",), package_file="__init__")
        levels = len(target) - len(target.lstrip("."))
        parts = tuple(target[levels:].split(".")) if target[levels:] else ()
        if levels:
            source = PurePosixPath(source_path).parts
            return index.exact(source[:-levels] + parts) if levels < len(source) else ""
        if not parts or parts[0] in sys.stdlib_module_names:
            return ""
        return index.under_source_root(parts, source_path, skip_packages=True)
    if language in {"typescript", "javascript"}:
        # A bare specifier needs package or alias metadata, even if a local file shares its name.
        if not target.startswith(("./", "../")) and target not in (".", ".."):
            return ""
        target = posixpath.normpath(posixpath.join(posixpath.dirname(source_path), target))
        if target == ".." or target.startswith("../"):
            return ""
        candidates = {target, f"{target}/index"}
        if target.lower().endswith((".js", ".jsx")) and target not in module_index:
            candidates.add(target.rsplit(".", 1)[0])
    else:
        candidates = {target, target.replace(".", "/")}
    if language in {"typescript", "javascript"}:
        # Bare stems in unrelated directories and packages in another language are not local targets.
        suffixes = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
        paths = {
            p
            for key in candidates
            for p in (key, *(key + ext for ext in suffixes))
            if p.endswith(suffixes) and module_index.get(p) == p
        }
        return next(iter(paths)) if len(paths) == 1 else ""
    matches = {module_index[key] for key in candidates if module_index.get(key)}
    return next(iter(matches)) if len(matches) == 1 else ""


def build_module_index(
    file_items: list[dict[str, Any]],
    file_texts: dict[str, str] | None = None,
) -> dict[str, str]:
    index: dict[str, str] = {}
    for item in file_items:
        path = str(item.get("path") or "")
        language = str(item.get("language") or "")
        file_path = Path(path)
        without_suffix = str(file_path.with_suffix(""))
        candidates = {path, without_suffix, file_path.stem, without_suffix.replace("/", ".")}
        if language == "java" and file_texts is not None:
            candidates.update(f"java:{name}" for name in java_types(file_texts[path]))
        if language == "python" and file_path.name == "__init__.py":
            candidates.add(str(file_path.parent).replace("/", "."))
        for candidate in candidates:
            if candidate:
                if index.setdefault(candidate, path) != path:
                    index[candidate] = ""
    return index


def language_for_file_item(file_items: list[dict[str, Any]], relative_path: str) -> str:
    for item in file_items:
        if str(item.get("path") or "") == relative_path:
            return str(item.get("language") or "unknown")
    return "unknown"


__all__ = ["build_module_index", "extract_import_targets", "language_for_file_item", "resolve_import_target"]
