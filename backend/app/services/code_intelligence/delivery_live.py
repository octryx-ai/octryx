"""Join an isolated collector's bounded history to operator policy and a published Git snapshot."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from octryx_code_intelligence.delivery import correlate
from octryx_code_intelligence.delivery_channel import read_channel
from octryx_code_intelligence.delivery_proof import assess
from octryx_code_intelligence.delivery_watch import read_history

from .delivery_refresh import build_for, document, measurements, rebuild

_SCOPE = ("workspace_id", "source_repository", "deployment_repository", "environment", "component")
_FIXED = ("deployment_revision", "desired_digest", "desired_version")
_CURRENT = ("runtime_digest", "observed_version", "observed_digest", "job_uid", "job_status", "completed_at",
            "observed_at", "sync_status")


def watch_directory(root: Path, snapshot: dict) -> Path:
    key = json.dumps([snapshot[k] for k in _SCOPE], separators=(",", ":")).encode()
    return root / "watches" / hashlib.sha256(key).hexdigest()


def _proof(trace, commits, policy, now, folder):
    build = build_for(folder, policy, trace["runtime_digest"], trace["source_repository"])
    policy = measurements(folder, policy, trace)
    proof = assess(trace, policy, commits=commits, build=build, now=now)
    trace.update(proof)
    trace["effect_status"] = "verified" if proof["effect_verified"] else "unverified"
    if any(c["status"] == "failed" for c in proof["checks"]):
        trace["effect_status"] = "failed"


def read_trace(root: Path, row, commits: set[str], graph=None) -> dict | None:
    now = datetime.now(UTC)
    base = row.model_dump()
    folder = watch_directory(root, base)
    fallback = correlate(base, commits, now=now)
    changed = graph and graph[:2] != (row.source_revision, row.deployment_revision)
    mismatch = {"status": "revision_mismatch"} if fallback else None
    try:
        if not folder.exists():
            if changed:
                return mismatch
            return fallback
        policy = document(folder / "policy.json")
        if changed and not policy.get("refresh"):
            return mismatch
        if policy["scope"] != {k: base[k] for k in _SCOPE}:
            raise ValueError("Observation target mismatch")
        if policy.get("channel") == "kubernetes":
            history, _ = read_channel(folder.name)
        else:
            history = read_history(folder / "live" / "history.json")
        if not history:
            raise ValueError("No samples")
        last = history[-1]
        if graph and policy.get("refresh"):
            base = rebuild(base, policy, last, graph, folder)
        if any(last[k] != base[k] for k in _FIXED) or (not changed and policy["source_tag"] != last["source_tag"]):
            return {"status": "snapshot_changed", "effect_verified": False} if fallback else None
        current = type(row).model_validate({**base, **{k: last[k] for k in _CURRENT}})
        if datetime.fromisoformat(current.observed_at) < datetime.fromisoformat(row.observed_at):
            raise ValueError("Observation predates snapshot")
        trace = correlate(current.model_dump(), commits, now=now)
        if trace is None:
            return None
        trace["observation_count"] = len(history)
        trace["watch"] = "stale" if trace["status"] == "stale" else "current"
        if changed:
            trace["refreshed"] = True
        _proof(trace, commits, policy, now, folder)
        return trace
    except (OSError, KeyError, TypeError, AttributeError, ValueError, RecursionError, OverflowError):
        if changed:
            return mismatch
        return {"status": "watch_unavailable", "effect_verified": False} if fallback else None
