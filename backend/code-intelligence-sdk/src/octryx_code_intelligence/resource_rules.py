"""Classify configuration values as file references by their key and file name."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from urllib.parse import unquote

from .resource_paths import file_name, is_local
from .resource_scalars import Scalar

_KUSTOMIZE_NAMES = ("kustomization.yaml", "kustomization.yml", "Kustomization")
_KUSTOMIZE_DIRECTORIES = frozenset("resources bases components generators transformers validators".split())
_KUSTOMIZE_FILES = frozenset(
    {
        ("patchesStrategicMerge",),
        ("crds",),
        ("configurations",),
        ("patches", "path"),
        ("patchesJson6902", "path"),
        ("replacements", "path"),
        ("openapi", "path"),
        ("helmCharts", "valuesFile"),
        ("helmCharts", "additionalValuesFiles"),
        *((kind, key) for kind in ("configMapGenerator", "secretGenerator") for key in ("files", "envs", "env")),
    }
)
_TASK_INCLUDES = frozenset("import_tasks include_tasks import_playbook include_vars vars_files".split())


@dataclass(frozen=True, slots=True)
class Reference:
    value: str
    line: int
    relation: str = "references"
    # Explicit references are reported when they are local but do not resolve.
    explicit: bool = False
    # None resolves from the source directory; "" is the repository root.
    base: str | None = None
    root_fallback: bool = False
    # File names that represent a referenced directory.
    manifests: tuple[str, ...] = ()
    inferred: bool = False


def generic_reference(value: str, line: int) -> Reference | None:
    """Accept a complete path-shaped value; bare names only ever resolve to siblings."""
    nested = "/" in value or "\\" in value
    if not is_local(value) or not (nested or "." in value):
        return None
    return Reference(value, line, root_fallback=nested)


def classified_references(source: str, scalars: Iterator[Scalar]) -> Iterator[Reference]:
    for scalar in scalars:
        if reference := _classify(source, scalar):
            yield reference


def _classify(source: str, scalar: Scalar) -> Reference | None:
    keys, value, line = scalar.keys, scalar.value, scalar.line
    key = keys[-1] if keys else ""
    name = file_name(source)
    if name in _KUSTOMIZE_NAMES:
        if len(keys) == 1 and key in _KUSTOMIZE_DIRECTORIES:
            return Reference(value, line, "includes", explicit=True, manifests=_KUSTOMIZE_NAMES)
        if keys in _KUSTOMIZE_FILES:
            path = value.partition("=")[2] if key == "files" and "=" in value else value
            return Reference(path, line, explicit=True)
    if name in ("Chart.yaml", "requirements.yaml") and keys == ("dependencies", "repository"):
        if not value.startswith("file://"):
            return None
        return Reference(value[7:], line, "includes", explicit=True, manifests=("Chart.yaml",))
    if key == "$ref":
        return Reference(unquote(value.partition("#")[0]), line, "schema_ref", explicit=True)
    if key == "$schema":
        return Reference(unquote(value.partition("#")[0]), line, "schema_ref")
    if scalar.tag == "!include":
        return Reference(value, line, "includes", explicit=True)
    if keys == ("extends",):
        return Reference(value, line, "extends")
    if keys[-2:] == ("extends", "file"):
        return Reference(value, line, "extends", explicit=True)
    if keys == ("include", "local") or (name == ".gitlab-ci.yml" and keys == ("include",)):
        return Reference(value.removeprefix("/"), line, "includes", explicit=True, base="")
    if keys in (("include",), ("include", "path")):
        return Reference(value, line, "includes", root_fallback="/" in value)
    if key.rpartition(".")[2] in _TASK_INCLUDES:
        return Reference(value, line, "includes")
    if key == "uses" and source.startswith(".github/") and value.startswith("./"):
        return Reference(value, line, "includes", explicit=True, base="", manifests=("action.yml", "action.yaml"))
    if key == "volumes" and value.startswith(("./", "../")):
        return Reference(value.partition(":")[0], line)
    return generic_reference(value, line)
