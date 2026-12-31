"""Operator-side evidence collection from trusted local Git mirrors. No checkout or repository execution."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from .delivery_collect import collect

__all__ = ["YamlLoader", "gather", "main", "manifest_parameters"]

# A safe loader for untrusted YAML text, such as PyYAML's safe_load from the delivery extra.
YamlLoader = Callable[[str], Any]

_SHA = re.compile("[0-9a-f]{40}")
_LIMIT = 100


def _git(repo: str, *args: str) -> str:
    result = subprocess.run(
        ["git", "--no-replace-objects", "-C", repo, *args],
        capture_output=True, timeout=20, check=False,
    )
    if result.returncode:
        raise ValueError("Cannot verify Git evidence")
    return result.stdout.decode().strip()


def _resolve(repo: str, head: str, tag: str) -> str | None:
    tokens = [t for t in re.split("[^a-zA-Z0-9]+", tag) if re.fullmatch("[a-f0-9]{7,40}", t)]
    found = set()
    for token in tokens:
        matches = _git(repo, "rev-parse", "--disambiguate=" + token).splitlines()
        if len(matches) > 1:
            return None
        if matches and _git(repo, "cat-file", "-t", matches[0]) == "commit":
            found.add(matches[0])
    if len(found) != 1:
        return None
    sha = found.pop()
    try:
        return sha if _git(repo, "merge-base", sha, head) == sha else None
    except ValueError:
        return None


def manifest_parameters(text: str, config: dict, load_yaml: YamlLoader) -> tuple[str, str, str]:
    """Read one unambiguous source tag, digest and version for the configured Argo target."""
    try:
        data = load_yaml(text)
    except Exception:  # Each parser has its own error type, and its message can quote the manifest.
        raise ValueError("Invalid YAML") from None
    meta = data["metadata"]
    spec = data["spec"]
    if (data["kind"] != "Application" or meta["name"] != config["application"]
            or meta["namespace"] != config["argo_namespace"]
            or spec["destination"].get("server") != "https://kubernetes.default.svc"
            or spec["destination"]["namespace"] != config["namespace"]):
        raise ValueError("Manifest target mismatch")
    params = spec["source"]["helm"]["parameters"]

    def one(key):
        values = [p["value"] for p in params if p["name"] == config[key]]
        if len(values) != 1 or not isinstance(values[0], str):
            raise ValueError("Manifest parameter missing or ambiguous")
        return values[0]

    return one("parameter"), one("digest_parameter"), one("version_parameter")


def _manifest(repo: str, revision: str, path: str, config: dict, load_yaml: YamlLoader):
    spec = f"{revision}:{path}"
    if int(_git(repo, "cat-file", "-s", spec)) > 512_000:
        raise ValueError("Manifest too large")
    return manifest_parameters(_git(repo, "cat-file", "blob", spec), config, load_yaml)


def gather(config: dict, source: str, deployment: str, load_yaml: YamlLoader) -> dict:
    fields = ("context", "namespace", "argo_namespace", "application", "parameter", "digest_parameter",
              "version_parameter", "job_prefix", "container", "image_repository")
    facts = collect({key: config[key] for key in fields}, include_pods=True)
    head, revision = config["source_revision"], facts["deployment_revision"]
    path = config["manifest"]
    if not _SHA.fullmatch(head) or not _SHA.fullmatch(revision):
        raise ValueError("Full revisions required")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*", path) or ".." in path.split("/"):
        raise ValueError("Expected a relative Git path")
    for repo, sha in ((source, head), (deployment, revision)):
        shallow = _git(repo, "rev-parse", "--is-shallow-repository") != "false"
        if shallow or _git(repo, "cat-file", "-t", sha) != "commit":
            raise ValueError("Complete Git mirror required")
    desired = facts.pop("source_tag"), facts["desired_digest"], facts["desired_version"]
    if _manifest(deployment, revision, path, config, load_yaml) != desired:
        raise ValueError("Controller parameters differ from the Git manifest")
    commits = _git(deployment, "log", "--first-parent", "--format=%H", "-n", str(_LIMIT + 1),
                   revision, "--", path).splitlines()
    rows = []
    incomplete = len(commits) > _LIMIT or not commits
    if commits and not incomplete:
        # A path may have moved here. The first-parent path scan cannot attest its predecessor.
        incomplete = len(_git(deployment, "rev-list", "--parents", "-n", "1", commits[-1]).split()) > 1
    for i, sha in enumerate(commits[:_LIMIT]):
        try:
            tag, digest, version = _manifest(deployment, sha, path, config, load_yaml)
        except (KeyError, TypeError, ValueError):
            incomplete = True
            break
        if digest not in (facts["desired_digest"], facts["observed_digest"], facts["runtime_digest"]):
            continue
        key = (tag, digest, version)
        if rows and rows[-1][0] == key and rows[-1][1] == i - 1:
            rows.pop()
        rows.append((key, i, sha))
    links = [
        dict(revision=sha, source_commit=_resolve(source, head, tag), digest=digest, version=version)
        for (tag, digest, version), _, sha in rows
    ]
    keys = ("workspace_id", "source_repository", "source_revision", "deployment_repository",
            "environment", "component", "manifest")
    return {**{k: config[k] for k in keys}, **facts, "links": links, "history_incomplete": incomplete}


def main(arguments: Sequence[str], load_yaml: YamlLoader) -> None:
    """Print one observation for a configuration file, a source mirror and a deployment mirror."""
    config, source, deployment = arguments
    print(json.dumps([gather(json.loads(Path(config).read_text()), source, deployment, load_yaml)]))


if __name__ == "__main__":
    sys.exit("This collector needs a YAML loader. Call main(arguments, load_yaml) as shown in DELIVERY.md.")
