"""Derive current evidence from immutable graph files and operator-owned inputs, without rewriting other targets."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import yaml
from octryx_code_intelligence.delivery_git import manifest_parameters

from .delivery_build import verify_build
from .storage_runtime import repository_storage_dir


def document(path: Path) -> dict:
    with path.open("rb") as handle:
        raw = handle.read(65537)
    if len(raw) > 65536:
        raise ValueError("Oversized evidence")
    result = json.loads(raw)
    if not isinstance(result, dict):
        raise ValueError("Expected an object")
    return result


def build_for(folder, policy, digest, source):
    if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        return {"status": "unverified", "commit": None}
    try:
        record = document(folder / "builds" / (digest[7:] + ".json"))
    except FileNotFoundError:
        record = policy.get("build", {})
    return verify_build(
        record, public_key_pem=policy.get("public_key", "").encode(), digest=digest,
        image_repository=policy["image_repository"], source_repository=source,
    )


def feed_path(folder, binding):
    data = json.dumps(binding, sort_keys=True, separators=(",", ":")).encode()
    return folder / "measurements" / (hashlib.sha256(data).hexdigest() + ".json")


def measurements(folder, policy, trace):
    # A producer can supply samples only. It cannot modify a check, a key or the execution receipt.
    if not policy.get("measurement_feed"):
        return policy
    binding = {k: trace[k] for k in ("job_uid", "runtime_digest", "completed_at")}
    try:
        feed = document(feed_path(folder, binding))
    except FileNotFoundError:
        feed = {}
    samples = feed.get("samples", []) if feed.get("scope") == policy["scope"] else []
    if not isinstance(samples, list) or len(samples) > 100:
        raise ValueError("Invalid samples")
    checks = policy.get("checks", [])
    if any(c["kind"] == "outcome" and not (c.get("source") and c.get("window_seconds")) for c in checks):
        raise ValueError("Outcome producer and window required")
    # A fresh CI signature can establish a new execution. Never transfer an old receipt to it.
    updated = dict(policy, samples=samples)
    if binding != policy.get("binding") and "execution" not in policy:
        updated["binding"] = binding
    return updated


def rebuild(base, policy, latest, graph, folder):
    source, deployment, file_hash = graph
    if latest["deployment_revision"] != deployment or not re.fullmatch("[0-9a-f]{40}", deployment):
        raise ValueError("Controller and admitted deployment differ")
    root = repository_storage_dir(base["deployment_repository"])
    path = root / base["workspace_id"] / base["deployment_repository"] / deployment / base["manifest"]
    if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
        raise ValueError("Invalid manifest path")
    with path.open("rb") as stream:
        raw = stream.read(512001)
    if len(raw) > 512000 or hashlib.sha256(raw).hexdigest() != file_hash:
        raise ValueError("Manifest differs from the published graph")
    tag, digest, version = manifest_parameters(raw.decode(), policy["refresh"], yaml.safe_load)
    if (tag, digest, version) != (latest["source_tag"], latest["desired_digest"], latest["desired_version"]):
        raise ValueError("Manifest differs from the observed controller")
    if (source, deployment) == (base["source_revision"], base["deployment_revision"]):
        return base
    # Do not copy the old revision's history. Only reconstruct the current manifest reference.
    commit = build_for(folder, policy, digest, base["source_repository"])["commit"]
    tokens = {x for x in re.split("[^a-zA-Z0-9]+", tag) if re.fullmatch("[0-9a-f]{40}", x)}
    if not commit and len(tokens) == 1:
        commit = tokens.pop()
    if not commit and source == base["source_revision"] and tag == policy["source_tag"] and (
        digest, version
    ) == (base["desired_digest"], base["desired_version"]):
        matches = {x["source_commit"] for x in base["links"] if x["digest"] == digest and x["version"] == version}
        if len(matches) == 1:
            commit = matches.pop()
    if not commit:
        raise ValueError("Missing unambiguous source reference")
    link = dict(revision=deployment, source_commit=commit, digest=digest, version=version)
    return dict(base, source_revision=source, deployment_revision=deployment, desired_version=version,
                desired_digest=digest, links=[link], history_incomplete=True)
