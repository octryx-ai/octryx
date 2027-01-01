"""Turn bounded delivery evidence into review candidates, never deployment assertions."""

from __future__ import annotations

from urllib.parse import urlencode

__all__ = ["delivery_signals"]


def delivery_signals(report: dict, *, closed: bool) -> list[dict]:
    if not report.get("commits") or not report.get("work_item_id"):
        return []
    ticket = report["work_item_key"]
    href = "/chat?" + urlencode(dict(area="work", workspace_id=report["workspace_id"],
                                     work_item_id=report["work_item_id"]))
    signals = []
    for row in report.get("delivery", []):
        status = row["status"]
        if status in {"snapshot_changed", "stale", "watch_unavailable"}:
            continue  # Never interpret an obsolete observation as current.
        target = f'{row["component"]} · {row["environment"]}'
        desired, actual = row.get("desired_version"), row.get("job_version")
        relevant = [link for link in row["manifest_changes"] if link.get("source_commit")
                    and link.get("digest") == row.get("desired_digest") and link.get("version") == desired]
        if not relevant and not row.get("checks"):
            continue
        evidence = [row["manifest"], row["deployment_revision"]]
        evidence += [x["source_commit"] for x in row["manifest_changes"] if x.get("source_commit")]
        evidence += [row[k] for k in ("job_uid", "runtime_digest", "desired_digest") if row.get(k)]
        mismatch = row.get("artifact_comparison") in {"different_digest", "different_version"}
        if row.get("effect_status") == "failed":
            failed = sorted(c["id"] for c in row["checks"] if c["status"] == "failed")
            kind = "effect_failed"
            reason = "A post-deployment check failed. Review " + ", ".join(failed) + "."
            evidence.extend(failed)
        elif relevant and status == "pod_completed" and mismatch:
            kind = "delivery_drift"
            reason = f"Desired {desired}, last completed job {actual}. Compare the artifacts before assuming rollout."
            if closed:
                reason = "Work marked complete. " + reason
        elif relevant and row.get("job_status") == "failed":
            kind, reason = "job_failed", "The observed job failed. Check the run before relying on this change."
        elif relevant and closed and status != "pod_completed":
            kind = "delivery_gap"
            reason = "Work marked complete. No successful execution is confirmed for this target."
        elif row.get("checks") and not row.get("effect_verified"):
            kind = "effect_unknown"
            reason = "Execution reported. The expected outcome still needs independent evidence."
        else:
            continue
        signals.append(dict(kind=kind, subject=f"{ticket} · {target}", reason=reason, evidence=evidence,
                            observed_at=row.get("observed_at"), desired=desired, actual=actual,
                            href=href, version=[row["source_repository"], row["deployment_repository"],
                                                desired, actual, row.get("sync_status"), closed]))
    if report.get("delivery_status") in {"revision_mismatch", "partial"}:
        signals.append(dict(kind="delivery_evidence_gap", subject=ticket, href=href,
                            reason="Some runtime evidence is outdated or incomplete. Check the current revision.",
                            evidence=[c["commit"] for c in report["commits"][:3]], version=report["delivery_status"]))
    return signals
