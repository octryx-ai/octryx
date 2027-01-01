"""Static Helm template and Argo CD Application dependencies. Nothing is rendered or executed.

EXTRACTED: a template reads metadata declared in the Chart.yaml of its own chart.
INFERRED: defaults that a release may override, named templates whose caller supplies the
context, and Argo CD sources whose repository and revision are not known to be this snapshot.

Dynamic lookups, keys below flow collections or aliases in values.yaml, templated Argo CD
manifests and ApplicationSets are not resolved. Results never contain keys, values or URLs.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from typing import Any

from .diagnostics import cap_warnings
from .resource_paths import file_name, is_local, join_path, parent_directory
from .resource_scalars import split_key, yaml_scalars
from .resource_scan import chart_root
from .resources import MAX_DEPTH, MAX_FILE_CHARS, MAX_WARNINGS, dependency_edge
from .template_fields import ScanStopError, template_fields

_CHART_KEYS = (
    "name home sources version description keywords maintainers icon condition tags appVersion "
    "deprecated annotations kubeVersion dependencies type"
).split()
_CHART_FIELDS = {"APIVersion": "apiVersion", **{key[0].upper() + key[1:]: key for key in _CHART_KEYS}}
_LIBRARY = re.compile(r"""^type:[ \t]*["']?library\b""", re.MULTILINE)
_PROPERTIES = re.compile(r"(?:[&!]\S*\s*)*")
_DOCUMENT = re.compile(r"^---(?=\s|$)", re.MULTILINE)

_Keys = tuple[str, ...]
_Found = tuple[str, str, int, str]  # target, relation, line, confidence


def helm_graph(files: Mapping[str, str]) -> dict[str, Any]:
    """Return dependency edges and warnings for canonical paths; nodes come from resource_graph."""
    result, _ = scan_helm(files)
    result["warnings"] = cap_warnings(result["warnings"], MAX_WARNINGS)
    return result


def scan_helm(files: Mapping[str, str]) -> tuple[dict[str, Any], bool]:
    """Return the rows of ``helm_graph`` with every distinct warning, and whether input was omitted."""
    edges: dict[tuple[str, str, str], tuple[str, int]] = {}
    warnings: list[str] = []
    incomplete = False
    cache: dict[str, set[_Keys]] = {}
    charts = [parent_directory(path) for path in files if file_name(path) == "Chart.yaml"]
    for source in sorted(files):
        root = chart_root(source, files)
        if root is None and not source.endswith((".yaml", ".yml")):
            continue
        text = _text(files, source)
        if text is None:
            warnings.append(f"file not scanned for Helm references: {source}")
            incomplete = True
            continue
        if root is None:
            found = _argo_references(source, text, files, charts, warnings)
        else:
            found = _chart_references(root, text, files, cache)
        try:
            for target, relation, line, confidence in found:
                if target != source:
                    key, evidence = (source, target, relation), (confidence, line)
                    # "EXTRACTED" sorts first: keep the strongest evidence, then the earliest line.
                    edges[key] = min(evidence, edges.get(key, evidence))
        except ScanStopError as stop:
            warnings.append(f"{stop}: {source}")
            incomplete = True
    rows = [
        {**dependency_edge(*key, line), "confidence": confidence} for key, (confidence, line) in sorted(edges.items())
    ]
    return {"edges": rows, "warnings": list(dict.fromkeys(warnings))}, incomplete


def _text(files: Mapping[str, str], path: str) -> str | None:
    text = files.get(path)
    return text.removeprefix("\ufeff") if isinstance(text, str) and len(text) <= MAX_FILE_CHARS else None


def _chart_references(root: str, text: str, files: Mapping[str, str], cache: dict[str, set[_Keys]]) -> Iterator[_Found]:
    prefix = f"{root}/" if root else ""
    chart, values = f"{prefix}Chart.yaml", f"{prefix}values.yaml"
    for path in (chart, values):
        if path not in cache:
            content = _text(files, path) or ""
            # Library templates only run with the context of the chart that includes them.
            library = path == chart and _LIBRARY.search(content)
            cache[path] = set() if library else _mapping_keys(content)
    if not cache[chart]:
        return
    for name, keys, line, helper in template_fields(text, MAX_DEPTH):
        if name == "Values" and keys in cache[values]:
            yield values, "helm_values", line, "INFERRED"
        elif name == "Chart" and (_CHART_FIELDS.get(keys[0]),) in cache[chart]:
            yield chart, "helm_chart", line, "INFERRED" if helper else "EXTRACTED"


def _mapping_keys(text: str) -> set[_Keys]:
    """Return key paths of nested block mappings in the first document, excluding list items."""
    keys: set[_Keys] = set()
    stack: list[tuple[int, str]] = []
    skip: int | None = None
    for raw in text.split("\n"):
        content = raw.strip()
        if _DOCUMENT.match(raw) and keys:
            break
        indent = len(raw) - len(raw.lstrip(" "))
        if not content or (skip is not None and indent > skip):
            continue  # Deeper lines continue a list item, scalar or flow collection.
        if content.startswith("#"):
            continue
        skip = None
        if content == "-" or content.startswith("- "):
            skip = indent
            continue
        key, value = split_key(content)
        if key is None:
            continue
        while stack and stack[-1][0] >= indent:
            stack.pop()
        stack.append((indent, key))
        keys.add(tuple(name for _, name in stack))
        value = _PROPERTIES.sub("", value, count=1)
        if value and not value.startswith("#"):
            skip = indent
    return keys


def _argo_references(
    source: str, text: str, files: Mapping[str, str], charts: list[str], warnings: list[str]
) -> Iterator[_Found]:
    offset = 0
    for document in _DOCUMENT.split(text):
        fields: dict[_Keys, list[tuple[str, int]]] = {}
        if "argoproj.io/" in document:
            for scalar in yaml_scalars(document):
                fields.setdefault(scalar.keys, []).append((scalar.value, scalar.line + offset))
        offset += document.count("\n")
        kinds = [value for key in ("apiVersion", "kind") for value, _ in fields.get((key,), [])]
        if len(kinds) != 2 or not kinds[0].startswith("argoproj.io/") or kinds[1] != "Application":
            continue
        if any(keys[:2] == ("spec", "sources") for keys in fields):
            warnings.append(f"multiple Argo CD sources not analyzed: {source}")
            continue
        paths = fields.get(("spec", "source", "path"), [])
        if len(paths) != 1 or ("spec", "source", "chart") in fields or not is_local(paths[0][0]):
            continue
        root, line = join_path("", paths[0][0]), paths[0][1]
        if root is None or root not in charts:
            continue
        # The source repository may be rooted elsewhere, so another chart with this suffix is a rival.
        if sum(not root or f"/{chart}".endswith(f"/{root}") for chart in charts) != 1:
            warnings.append(f"ambiguous local chart: {source}:{line}")
            continue
        yield f"{root}/Chart.yaml".lstrip("/"), "argocd_chart", line, "INFERRED"
        for value, line in fields.get(("spec", "source", "helm", "valueFiles"), []):
            target = join_path(root, value) if is_local(value) and not value.endswith("/") else None
            if target in files:
                yield target, "argocd_values", line, "INFERRED"


__all__ = ["helm_graph"]
