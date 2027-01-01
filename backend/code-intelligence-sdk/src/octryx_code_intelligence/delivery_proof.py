"""Independent evidence for an image build, a runtime checkout and its measured outcome."""

from __future__ import annotations

import math
import re
from datetime import UTC, datetime, timedelta

from .delivery import MAX_AGE

__all__ = ["assess", "execution", "measure"]

_SOURCE = re.compile(r"[a-zA-Z0-9_.:/@-]{1,256}")


def execution(lines, *, change_id: str) -> dict:
    """Extract only a single full checkout and an exact, successful change from an operator-selected log."""
    if not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,256}", change_id):
        raise ValueError("Invalid change identifier")
    commits = []
    results = []
    for n, line in enumerate(lines):
        if n >= 100_000 or len(line) > 65536:
            return {}
        text = line.strip()
        if text.startswith("Commit ID:"):
            match = re.fullmatch(r"Commit ID:\s+([a-f0-9]{40})(?: \(([a-f0-9]{7,40})\))?", text)
            if not match or not match[1].startswith(match[2] or ""):
                return {}
            commits.append((n, match[1]))
        if text.startswith(change_id + " "):
            results.append((n, bool(re.fullmatch(
                re.escape(change_id) + r" executed successfully \([1-9]\d* statements? executed\)", text))))
    if len(commits) != 1 or len(results) != 1 or commits[0][0] >= results[0][0] or not results[0][1]:
        return {}
    return {"commit": commits[0][1], "change_id": change_id, "status": "reported_success"}


def _fresh(at: str, completed: str, now: datetime, max_age: timedelta = MAX_AGE) -> bool:
    stamp = datetime.fromisoformat(at)
    return datetime.fromisoformat(completed) <= stamp <= now and now - stamp <= max_age


def _sourced(check: dict) -> bool:
    """Configuring either field opts an outcome into the producer contract, which then requires both."""
    return check["kind"] == "outcome" and ("source" in check or "window_seconds" in check)


def _window(check: dict, sample: dict) -> timedelta | None:
    """Return how long a sample stays valid after its observation, or None if the producer contract is unmet."""
    source, seconds, unit = check["source"], check["window_seconds"], check["unit"]
    if not _SOURCE.fullmatch(source) or sample["source"] != source:
        return None
    if type(seconds) is not int or not 1 <= seconds <= MAX_AGE.total_seconds():
        return None
    if not isinstance(unit, str) or not unit.strip():
        return None
    return timedelta(seconds=seconds)


def measure(check: dict, sample: dict, *, completed: str, now: datetime) -> str:
    """Evaluate an independent metric against operator policy. No SQL or executable predicates."""
    try:
        max_age = _window(check, sample) if _sourced(check) else MAX_AGE
        if max_age is None:
            return "unknown"
        if not _fresh(sample["observed_at"], completed, now, max_age) or check["id"] != sample["id"]:
            return "unknown"
        if check["kind"] == "index":
            return sample["status"] if sample["status"] in ("passed", "failed") else "unknown"
        if check["kind"] != "outcome" or sample["unit"] != check["unit"]:
            return "unknown"
        lower, upper, value = check["min"], check["max"], sample["value"]
        if not all(type(v) in (float, int) and math.isfinite(v) for v in (lower, upper, value)) or lower > upper:
            return "unknown"
        return "passed" if lower <= value <= upper else "failed"
    except (KeyError, TypeError, ValueError, OverflowError):
        return "unknown"


def assess(trace: dict, policy: dict, *, commits: set[str], build: dict, now: datetime) -> dict:
    """Assess observations scoped to one component. Never infer business success from a completed process."""
    verdict = {"checkout": "unknown", "checks": [], "effect_verified": False,
               "build": {"status": "unverified", "commit": None}}
    if trace["status"] != "pod_completed" or not trace.get("job_uid") or not trace.get("completed_at"):
        return verdict
    verdict["build"] = build
    binding = {key: trace[key] for key in ("job_uid", "runtime_digest", "completed_at")}
    if policy.get("binding") != binding:
        return verdict
    target = policy.get("change_commit")
    if target not in commits:
        return verdict
    if "execution" in policy:
        checkout = policy["execution"]
        if (checkout.get("commit") != target or checkout.get("status") != "reported_success"
                or not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,256}", checkout.get("change_id", ""))):
            return verdict
        verdict["checkout"] = "reported_success"
        verdict["checkout_commit"] = target
        verdict["change_id"] = checkout["change_id"]
    elif build["status"] != "verified" or build["commit"] != target:
        return verdict
    checks = policy.get("checks", [])
    if any(c.get("change_commit") != target for c in checks):
        return verdict
    samples = policy.get("samples", [])
    if len({c["id"] for c in checks}) != len(checks):
        return verdict
    # A producer named after the change under test is reporting on itself.
    subjects = [target, trace["job_uid"], trace["runtime_digest"], verdict.get("change_id")]
    for check in checks:
        named = [s for s in samples if s.get("id") == check["id"]]
        candidates = [s for s in named if s.get("binding") == binding and s.get("change_commit") == target]
        state = "unknown"
        # Under the producer contract a replayed or foreign sample is a conflict, not noise to skip.
        rejected = _sourced(check) and (len(named) != 1 or check.get("source") in subjects)
        if len(candidates) == 1 and not rejected:
            state = measure(check, candidates[0], completed=binding["completed_at"], now=now.astimezone(UTC))
        verdict["checks"].append({"id": check["id"], "kind": check["kind"], "status": state})
    verdict["effect_verified"] = any(c["kind"] == "outcome" for c in checks) and all(
        row["status"] == "passed" for row in verdict["checks"])
    return verdict
