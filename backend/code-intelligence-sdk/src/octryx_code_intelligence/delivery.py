"""Correlate exact, authorized ticket commits with revision-pinned operator observations.

Manifest references describe intent. Even a matching completed Job is not proof of its business effects.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

__all__ = ["MAX_AGE", "correlate"]

MAX_AGE = timedelta(minutes=15)


def correlate(snapshot: dict, commits: set[str], *, now: datetime) -> dict | None:
    """Use validated, same-scope inputs only. Never equate a mutable version with an artifact."""
    links = snapshot["links"]
    relevant = [link for link in links if link["source_commit"] in commits]
    if not relevant:
        return None
    observed = datetime.fromisoformat(snapshot["observed_at"])
    if observed.tzinfo is None or observed > now.astimezone(UTC):
        return None
    stale = now.astimezone(UTC) - observed > MAX_AGE
    desired = snapshot["desired_digest"]
    actual = snapshot["runtime_digest"] if snapshot["job_status"] == "completed" else None
    matching = [link for link in links if actual and link["digest"] == actual]
    sources = {link["source_commit"] for link in matching}
    if not actual or not matching:
        attribution = "unknown"
    elif len(sources) > 1:
        attribution = "ambiguous"
    elif None in sources or snapshot["history_incomplete"]:
        attribution = "unverified"
    elif sources & commits:
        attribution = "manifest_correlated"
    else:
        attribution = "not_exact_commit"
    if not actual:
        comparison = "unknown"
    elif actual != desired:
        comparison = "different_digest"
    elif snapshot["desired_version"] != snapshot["observed_version"]:
        comparison = "different_version"
    else:
        comparison = "same_artifact"
    return {
        **{key: value for key, value in snapshot.items()
           if key not in ("links", "workspace_id", "observed_digest", "observed_version")},
        "status": "stale" if stale else ("pod_completed" if actual else "unverified"),
        "job_digest": snapshot["observed_digest"],
        "job_version": snapshot["observed_version"],
        "manifest_changes": relevant,
        "artifact_comparison": comparison,
        "commit_attribution": attribution,
        "effect_verified": False,
    }
