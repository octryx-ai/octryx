"""Jenkins build notifications, and the jobs an alert target names."""

from collections.abc import Mapping
from typing import Any

from app.services.inbound_alert_sources.contract import CI_SOURCE, ProviderAlerts, TargetSection, bounded_text

MAX_JOBS = 20


def _section(raw: Any, errors: list[str], where: str) -> dict | None:
    if raw is None:
        return None
    jobs = raw.get("jenkins_jobs") if isinstance(raw, dict) and set(raw) == {"jenkins_jobs"} else None
    if not isinstance(jobs, list) or len(jobs) > MAX_JOBS or any(
            bounded_text(job, limit=200) is None for job in jobs):
        errors.append(f"{where}: ci takes jenkins_jobs, a list of up to {MAX_JOBS} job names")
        return None
    return {"jenkins_jobs": list(jobs)}


def _sent(payload: Any, headers: Mapping[str, str]) -> bool:
    # The notification has no header of its own: a named job with its build.
    return isinstance(payload, Mapping) and isinstance(payload.get("build"), Mapping) and bool(payload.get("name"))


SOURCE = ProviderAlerts(sections=(TargetSection("ci", _section),), run_events={CI_SOURCE: "Jenkins"}, sent=_sent,
                        order=40)
