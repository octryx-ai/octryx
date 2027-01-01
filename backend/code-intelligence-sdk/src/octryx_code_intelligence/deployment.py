"""Possible dependencies across deployment layouts. Never access the runtime filesystem."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from typing import NamedTuple

from .diagnostics import Diagnostics, cap_warnings
from .helm import scan_helm
from .resource_paths import canonical_path, join_path, parent_directory
from .resource_scan import chart_root
from .resources import (
    MAX_EDGES,
    MAX_FILE_CHARS,
    MAX_FILES,
    MAX_TOTAL_CHARS,
    MAX_WARNINGS,
    dependency_edge,
    index_files,
    scan_resources,
)
from .runtime_roots import RuntimeRoots
from .static_paths import MAX_BINDINGS, MAX_VALUE, substitute

_RUNTIME = re.compile(r"(?:/|\$\{([\w.-]+)\}/|\$([A-Za-z_]\w*)/)[\w./-]+")
_FORMATS = (".properties", ".config", ".ini", ".conf", ".cfg", ".cnf", ".env")
_PROPERTY = re.compile(r"(?:export\s+)?([\w.-]+)\s*=\s*(.*)")
_PATH_CHARS = re.compile(r"[\w./${}-]+")
_VARIABLE = re.compile(r"\$(?:\{([\w.-]+)\}|([A-Za-z_]\w*))")


class UnresolvedSite(NamedTuple):
    """Scan state of one unresolved site. ``value`` is raw content and must not reach public results."""

    source: str
    line: int
    value: str
    local: bool
    target: str | None
    conflicting: bool


SiteSink = Callable[[UnresolvedSite], None]


def _values(text: str, roots: RuntimeRoots) -> Iterator[tuple[int, str | None, bool, bool]]:
    """Yield line, path, locality and whether conflicting definitions left the path unresolved.

    A path of ``None`` marks a possible path that is too long to read or needs a definition beyond
    ``MAX_BINDINGS``. Unexpanded variables are supported only as the first component. A value with
    any other unexpanded variable is skipped.
    """
    # Only single definitions in the current section can feed a later property.
    lines = text.splitlines()
    counts = Counter(match[1] for raw in lines if (match := _PROPERTY.fullmatch(raw.strip())))
    known: dict[str, str] = {}
    conflicts: set[str] = set()
    omitted: dict[str, str] = {}  # Shapes of the definitions beyond MAX_BINDINGS.
    for line, raw in enumerate(lines, 1):
        content = raw.strip()
        if content.startswith("["):
            known.clear()
            conflicts.clear()
            omitted.clear()
        match = _PROPERTY.fullmatch(content)
        if not match:
            continue
        name, value = match.groups()
        value = value.partition(" #")[0].partition(" ;")[0].strip()
        if not value or "\x01" in value:
            continue
        if len(value) > MAX_VALUE:
            if "/" in value and _PATH_CHARS.fullmatch(value.strip("\"'")):
                yield line, None, False, False
            continue
        if value[0] in "\"'":
            if len(value) < 2 or value[-1] != value[0] or ("$" in value and value[0] == "'"):
                continue
            value = value[1:-1]
        expanded = substitute(value, known)
        variables = {match[1] or match[2] for match in _VARIABLE.finditer(value)}
        # A bound variable that is also defined here needs a usable definition to confirm the binding.
        conflicting = any(
            counts[variable] > 1
            or variable in conflicts
            or (variable in counts and variable not in known and roots.locate(f"${{{variable}}}") is not None)
            for variable in variables
        )
        # A definition that contradicts an explicit binding leaves its dependants unresolved.
        if expanded and counts[name] == 1 and roots.permits(name, expanded):
            if len(known) < MAX_BINDINGS:
                known[name] = expanded
            else:
                omitted[name] = _shape(expanded)
        elif conflicting or (expanded and not roots.permits(name, expanded)):
            conflicts.add(name)
        if not omitted.keys().isdisjoint(variables):
            usable = {key: omitted.get(key) or known[key] for key in variables if key in omitted or key in known}
            if shaped := substitute(value, usable):
                if counts[name] == 1:
                    omitted[name] = _shape(shaped)
                if "." in shaped.rsplit("/", 1)[-1]:
                    # Without the binding limit this value would have been read as a path.
                    yield line, None, False, False
        if expanded and "$" in value:
            yield line, expanded, not expanded.startswith("/"), False
        elif runtime := _RUNTIME.fullmatch(value):
            # An undeclared runtime root can suggest a mount. A conflicting declaration cannot.
            if (runtime[1] or runtime[2]) not in counts:
                yield line, value, False, False
            elif "." in value.rsplit("/", 1)[-1]:
                yield line, "", False, conflicting


def _shape(value: str) -> str:
    """Return a short stand-in that keeps only whether a value has a separator and a dotted last component."""
    return ("/" if "/" in value else "") + ("a.a" if "." in value.rsplit("/", 1)[-1] else "a")


def path_suffixes(path: str) -> Iterator[str]:
    """Yield the suffixes of two to eight components that can identify a file, longest first."""
    parts = path.split("/")
    for size in range(min(8, len(parts)), 1, -1):
        yield "/".join(parts[-size:])


def local_matches(source: str, value: str, paths: set[str]) -> set[str]:
    """Return the supplied paths that a relative value can name from its file or the repository root."""
    bases = [parent_directory(source)]
    if "/" in value and not value.startswith(("./", "../")):
        bases.append("")
    return {path for base in bases if (path := join_path(base, value)) in paths}


def _find_target(source: str, value: str, local: bool, paths: set[str], index: dict[str, str | None]) -> str | None:
    if local:
        matches = local_matches(source, value, paths)
        return matches.pop() if len(matches) == 1 else None
    if ".." not in value.split("/"):
        for suffix in path_suffixes(value):
            if suffix in index:
                return index[suffix]
    return None


def _deployment_edges(
    files: Mapping[str, str], paths: set[str], roots: RuntimeRoots, sink: SiteSink | None = None,
    *, strict_runtime: bool = False,
) -> tuple[list[dict], int, bool]:
    # Targets omitted from the content budget must still count against uniqueness.
    index: dict[str, str | None] = {}
    for path in paths:
        for tail in path_suffixes(path):
            index[tail] = None if tail in index else path
    edges = {}
    unresolved = 0
    incomplete = False
    for source, text in files.items():
        if not source.lower().endswith(_FORMATS) or text.lstrip().startswith("<"):
            continue
        for line, value, local, conflicting in _values(text, roots):
            if value is None:
                incomplete = True
                continue
            if value and "." not in value.rsplit("/", 1)[-1]:
                continue
            target = None if local else roots.locate(value)
            # In strict mode a suffix match is not evidence for a path outside every binding.
            if target is None and (local or not strict_runtime):
                target = _find_target(source, value, local, paths, index)
            if not target or target not in files:
                unresolved += 1
                if sink is not None:
                    sink(UnresolvedSite(source, line, value, local, target, conflicting))
            elif target != source and len(edges) < MAX_EDGES:
                # The edge limit must not stop the scan, or later unresolved paths would go uncounted.
                edges.setdefault((source, target), dependency_edge(source, target, "runtime_reference", line, True))
    return list(edges.values()), unresolved, incomplete


def configuration_graph(files: Mapping[str, str], *, runtime_roots: Mapping[str, str] | None = None) -> dict:
    """Combine literal references and separately labelled deployment candidates."""
    return configuration_report(files, runtime_roots=runtime_roots)[0]


def configuration_report(
    files: Mapping[str, str], *, runtime_roots: Mapping[str, str] | None = None, strict_runtime: bool = False
) -> tuple[dict, Diagnostics]:
    """Return ``configuration_graph`` with its counts and whether input was omitted from the scan.

    ``runtime_roots`` binds absolute mount prefixes or ``${NAME}`` tokens to canonical repository
    directories. A path below a binding resolves there or stays unresolved. Malformed bindings raise
    ``ValueError``. With ``strict_runtime``, absolute and variable paths without a binding always stay
    unresolved, even if exactly one supplied path has the same suffix.
    """
    return scan_configuration(files, RuntimeRoots(runtime_roots), strict_runtime=strict_runtime)


def scan_configuration(
    files: Mapping[str, str], roots: RuntimeRoots, sink: SiteSink | None = None, *, strict_runtime: bool = False
) -> tuple[dict, Diagnostics]:
    """Build the result of ``configuration_report`` and pass each unresolved runtime site to ``sink``."""
    result, incomplete = scan_resources(files)
    index = index_files(files, [])
    if len(index) == MAX_FILES and len(files) > len(index):
        # The truncated path inventory cannot establish a unique suffix.
        return _bounded(result, 0, incomplete=True)
    bounded = dict.fromkeys(index, "")
    remaining = MAX_TOTAL_CHARS
    for path, text in index.items():
        if not isinstance(text, str) or len(text) > MAX_FILE_CHARS:
            # scan_resources reads SQL up to a larger limit. Here its text matters only in a chart template.
            if not path.lower().endswith(".sql") or chart_root(path, index) is not None:
                incomplete = True
            continue
        if len(text) > remaining:
            incomplete = True
            break
        remaining -= len(text)
        bounded[path] = text
    paths = {path for original in files if (path := canonical_path(original))}
    edges, unresolved, values_omitted = _deployment_edges(bounded, paths, roots, sink, strict_runtime=strict_runtime)
    result["edges"].extend(edges)
    charts, charts_incomplete = scan_helm(bounded)
    result["edges"].extend(charts["edges"])
    result["warnings"].extend(charts["warnings"])
    if len(result["edges"]) > MAX_EDGES or len(edges) >= MAX_EDGES:
        result["edges"] = result["edges"][:MAX_EDGES]
        result["warnings"].append("configuration edge limit reached")
    if unresolved:
        result["warnings"].append(f"{unresolved} runtime paths unresolved or ambiguous")
    return _bounded(result, unresolved, incomplete=incomplete or values_omitted or charts_incomplete)


def _bounded(result: dict, unresolved: int, *, incomplete: bool) -> tuple[dict, Diagnostics]:
    warnings = list(dict.fromkeys(result["warnings"]))
    result["warnings"] = cap_warnings(warnings, MAX_WARNINGS)
    return result, Diagnostics(unresolved, len(warnings), len(warnings) > MAX_WARNINGS, incomplete)
