"""Explain unresolved runtime paths without repeating them. Uses the scan behind ``configuration_graph``."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal, NamedTuple

from .deployment import UnresolvedSite, local_matches, path_suffixes, scan_configuration
from .resource_paths import canonical_path
from .runtime_roots import RuntimeRoots

MAX_GAPS = 10_000
MAX_CANDIDATES = 20

GapReason = Literal[
    "unbound_path",  # The leading variable has no binding and no value that the scan could use.
    "conflicting_definitions",  # A variable is defined repeatedly, or not verifiably as its binding says.
    "parent_segment",  # The runtime path contains "..", so it was not compared with the supplied paths.
    "filename_only",  # No matching directory. A filename can suggest a binding but cannot prove it.
    "unbound_suffix_match",  # Strict mode only: one supplied path fits by suffix, but no binding confirms it.
    "ambiguous_suffix",  # Several supplied paths fit, by suffix or by base directory.
    "bound_target_missing",  # A binding names a path that was not supplied.
    "external_or_missing",  # No supplied path fits. The file may exist outside the repository.
    "inventory_omitted",  # The path was supplied more than once, so the scan left it out.
]


class RuntimeGap(NamedTuple):
    """One unresolved site. ``candidates`` are supplied paths that could fit, never a resolution."""

    path: str
    line: int
    reason: GapReason
    candidates: tuple[str, ...] = ()
    candidates_truncated: bool = False


class RuntimeGapReport(NamedTuple):
    """Gaps ordered by path and line. ``unresolved`` also counts sites beyond ``MAX_GAPS``.

    ``incomplete`` says that rows were dropped, that the configuration scan omitted any input, or that a
    path needed a variable definition beyond the binding limit. An empty report is then not a verified
    zero. Values excluded by ``runtime_reference_gaps`` do not set it.
    """

    gaps: tuple[RuntimeGap, ...]
    unresolved: int
    incomplete: bool


def runtime_reference_gaps(
    files: Mapping[str, str], *, runtime_roots: Mapping[str, str] | None = None, strict_runtime: bool = False
) -> RuntimeGapReport:
    """Return a reason for every runtime path that ``configuration_graph`` reads and leaves unresolved.

    A variable without a usable value is supported only as the first path component. The scan does not
    read ``/opt/${NAME}/run.ini`` with an undefined ``NAME`` as a path, so it yields neither a row nor
    an edge.

    Rows contain supplied paths, line numbers and fixed reasons, never configuration values.
    ``runtime_roots`` and ``strict_runtime`` have the meaning and validation of ``configuration_report``.
    """
    roots = RuntimeRoots(runtime_roots)
    classifier = _Classifier(files, roots)
    gaps: list[RuntimeGap] = []

    def record(site: UnresolvedSite) -> None:
        if len(gaps) < MAX_GAPS:
            gaps.append(classifier.gap(site))

    _, diagnostics = scan_configuration(files, roots, record, strict_runtime=strict_runtime)
    incomplete = diagnostics.incomplete or len(gaps) < diagnostics.unresolved
    return RuntimeGapReport(tuple(gaps), diagnostics.unresolved, incomplete)


class _Classifier:
    def __init__(self, files: Mapping[str, str], roots: RuntimeRoots) -> None:
        self._paths = {path for original in files if (path := canonical_path(original))}
        self._roots = roots
        self._tails: dict[str, list[str]] | None = None

    def gap(self, site: UnresolvedSite) -> RuntimeGap:
        reason, candidates = self._explain(site)
        kept = tuple(candidates[:MAX_CANDIDATES])
        return RuntimeGap(site.source, site.line, reason, kept, len(candidates) > len(kept))

    def _explain(self, site: UnresolvedSite) -> tuple[GapReason, list[str]]:
        if site.conflicting:
            return "conflicting_definitions", []
        if not site.value:
            return "unbound_path", []
        if site.target in self._paths:
            return "inventory_omitted", [site.target]
        if site.local:
            matches = sorted(local_matches(site.source, site.value, self._paths))
            return ("ambiguous_suffix", matches) if matches else ("external_or_missing", [])
        if ".." in site.value.split("/"):
            return "parent_segment", []
        if self._roots.locate(site.value) is not None:
            return "bound_target_missing", []
        if matches := self._suffix_matches(site.value):
            # The default scan resolves a single match, so only strict mode leaves one here.
            return ("ambiguous_suffix" if len(matches) > 1 else "unbound_suffix_match"), matches
        if self._tails and (hints := self._tails.get(site.value.rsplit("/", 1)[-1])):
            return "filename_only", hints
        # Without a binding for the whole value, a leading variable has none either.
        return ("unbound_path" if site.value.startswith("$") else "external_or_missing"), []

    def _suffix_matches(self, value: str) -> list[str]:
        if self._tails is None:
            # One pass over the inventory serves all sites. One entry above the limit reveals truncation.
            self._tails = {}
            for path in sorted(self._paths):
                for tail in (*path_suffixes(path), path.rsplit("/", 1)[-1]):
                    matches = self._tails.setdefault(tail, [])
                    if len(matches) <= MAX_CANDIDATES:
                        matches.append(path)
        return next((self._tails[tail] for tail in path_suffixes(value) if tail in self._tails), [])


__all__ = ["MAX_CANDIDATES", "MAX_GAPS", "GapReason", "RuntimeGap", "RuntimeGapReport", "runtime_reference_gaps"]
