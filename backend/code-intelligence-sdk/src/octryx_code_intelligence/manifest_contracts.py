"""Static CI manifest dependencies. No evaluation of pipelines, commands or remote URLs."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from .snapshot import Link, Ref

__all__ = ["Update", "manifest_link", "manifest_updates", "remote_identity"]

_BINDING = re.compile(r"""([A-Za-z_]\w*(?:\['\w+'\])?)\s*=\s*(['"])(https://[^\s'"]+)\2""")
_CLONE = re.compile(r"git clone (?:--branch [^\s;&|]+ )?(\S+) ([\w.-]+)")
_EDIT = re.compile(r"""sed -i '/- name: ([\w.\\-]+)\/\{n;s/value: [^\n]+ ([\w./-]+\.ya?ml)""")
_REMOTE = re.compile(r"(.+)/projects/([\w.-]+)/repos/([\w.-]+)")


@dataclass(frozen=True)
class Update:
    path: str
    line: int
    field: str


def remote_identity(url: str) -> tuple[str, str] | None:
    """Normalize web and clone paths on the same host, never compare just repository names."""
    try:
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.query
            or parsed.fragment
        ):
            return None
        host = parsed.hostname + (f":{parsed.port}" if parsed.port is not None else "")
    except ValueError:
        return None
    path = parsed.path.rstrip("/").removesuffix(".git")
    if not re.fullmatch(r"/[\w./-]+", path) or any(p in {"", ".", ".."} for p in path.split("/")[1:]):
        return None
    if match := _REMOTE.fullmatch(path):
        base, project, repo = match.groups()
        path = f"{base}/scm/{project.lower()}/{repo}"
    return host, path


def manifest_updates(script: str, remote: str) -> list[Update]:
    """Recognise a single literal checkout and a named field edit in its working directory."""
    identity = remote_identity(remote)
    if not identity or script.count("git clone ") != 1:
        return []
    bindings: dict[str, str] = {}
    folder = ""
    entered = False
    result = []
    for number, raw in enumerate(script.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if assignment := _BINDING.fullmatch(line):
            key, _, url = assignment.groups()
            if key in bindings:
                return []
            bindings[key] = url
        if clone := _CLONE.fullmatch(line):
            arg, folder = clone.groups()
            if arg.startswith("$" + "{") and arg.endswith("}"):
                key = arg[2:-1]
                if script.count(key) != 2:
                    return []
                arg = bindings.get(key, "")
            if folder in {".", ".."} or remote_identity(arg) != identity:
                return []
            continue
        if folder and not entered:
            if line != "cd " + folder:
                return []
            entered = True
            continue
        if not entered:
            continue
        if line.startswith(("cd ", "pushd ", "popd", '"""', "'''")):
            break
        if edit := _EDIT.fullmatch(line):
            field, path = edit.groups()
            field = field.replace(r"\\.", r"\.")
            if any(p in {"", ".", ".."} for p in path.split("/")) or "\\" in field.replace("\\.", ""):
                continue
            result.append(Update(path, number, field.replace("\\.", ".")))
    return result


def manifest_link(
    source: Ref, target: Ref, script_path: str, updates: list[Update], target_path: str, manifest: str
) -> Link | None:
    """Verify an existing named value slot. The link concerns file structure, not a deployed revision."""
    if source.repository == target.repository:
        return None
    fields = re.findall(r"(?m)^[ \t]*- name: ([\w.-]+)[ \t]*\n[ \t]+value: [^\n]+", manifest)
    for update in updates:
        if update.path == target_path and fields.count(update.field) == 1:
            return Link(source, target, "updates_manifest", script_path, update.line)
    return None
