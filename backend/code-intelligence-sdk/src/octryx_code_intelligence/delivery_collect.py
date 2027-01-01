"""Read-only delivery facts from one Argo CD application and its versioned Jobs.

The operator's own kubectl access is used. Only allowlisted, validated scalars are
returned. Errors name the failing field or command, never cluster content or kubectl output.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from .git_objects import COMMIT_ID, InputError

KUBECTL_TIMEOUT_SECONDS = 60
MAX_OUTPUT_BYTES = 64 * 1024 * 1024

_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_PARAMETER = re.compile(r"[A-Za-z0-9_][^\s\x00-\x1f\x7f]{0,252}")
_CONFIG = {
    "context": re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/@+-]{0,252}"),
    "namespace": re.compile(_LABEL),
    "argo_namespace": re.compile(_LABEL),
    "application": re.compile(rf"(?=.{{1,253}}\Z){_LABEL}(?:\.{_LABEL})*"),
    "parameter": _PARAMETER,
    "digest_parameter": _PARAMETER,
    "version_parameter": _PARAMETER,
    "job_prefix": re.compile(r"[a-z0-9][a-z0-9.-]{0,60}[.-]"),
    "container": re.compile(_LABEL),
    "image_repository": re.compile(
        r"(?=.{1,255}\Z)[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?(?::[0-9]{1,5})?"
        r"(?:/[a-z0-9]+(?:(?:\.|_|__|-+)[a-z0-9]+)*)+"
    ),
}
_TAG = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})", re.ASCII)
_SYNC_STATUS = re.compile(r"Synced|OutOfSync|Unknown")


def _checked_config(config: dict[str, str]) -> dict[str, str]:
    if not isinstance(config, dict) or set(config) != set(_CONFIG):
        raise InputError(f"config must have exactly these keys: {', '.join(_CONFIG)}")
    for key, pattern in _CONFIG.items():
        _text(config[key], pattern, f"config {key}")
    return dict(config)


def _text(value: Any, pattern: re.Pattern[str], label: str) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise InputError(f"{label} is missing or malformed")
    return value


def _field(value: Any, *path: str) -> Any:
    for index, key in enumerate(path):
        if not isinstance(value, dict) or key not in value:
            raise InputError(f"kubectl response lacks {'.'.join(path[: index + 1])}")
        value = value[key]
    return value


def _rows(value: Any, label: str) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise InputError(f"{label} is not a list of objects")
    return value


def _timestamp(value: Any, label: str) -> datetime:
    text = _text(value, _TIMESTAMP, label)
    try:
        return datetime.fromisoformat(text).astimezone(UTC)
    except (ValueError, OverflowError):
        raise InputError(f"{label} is not a valid time") from None


def _rfc3339(moment: datetime) -> str:
    return moment.isoformat().replace("+00:00", "Z")


def _kubectl_get(run: Callable[..., Any], context: str, namespace: str, *target: str) -> dict[str, Any]:
    command = [
        "kubectl",
        f"--context={context}",
        f"--namespace={namespace}",
        "--request-timeout=30s",
        "get",
        *target,
        "--output=json",
    ]
    # Errors are raised outside the handlers: the original exceptions carry kubectl output.
    result = None
    try:
        result = run(
            command,
            shell=False,
            check=False,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=KUBECTL_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError):
        pass
    if result is None or result.returncode != 0:
        raise InputError(f"kubectl get {target[0]} failed or timed out")
    if not isinstance(result.stdout, (bytes, str)) or len(result.stdout) > MAX_OUTPUT_BYTES:
        raise InputError(f"kubectl get {target[0]} output is missing or too large")
    document = None
    try:
        document = json.loads(result.stdout)
    except (ValueError, RecursionError):
        pass
    if not isinstance(document, dict):
        raise InputError(f"kubectl get {target[0]} did not return a JSON object")
    return document


def _helm_parameter(parameters: list[dict[str, Any]], name: str, pattern: re.Pattern[str], label: str) -> str:
    values = [row.get("value") for row in parameters if row.get("name") == name]
    if len(values) != 1:
        raise InputError(f"{label} must match exactly one Helm parameter")
    return _text(values[0], pattern, f"the value of {label}")


def _application_facts(document: dict[str, Any], config: dict[str, str]) -> dict[str, str]:
    expected = {
        ("kind",): "Application",
        ("metadata", "name"): config["application"],
        ("metadata", "namespace"): config["argo_namespace"],
        ("spec", "destination", "server"): "https://kubernetes.default.svc",
        ("spec", "destination", "namespace"): config["namespace"],
    }
    for path, value in expected.items():
        if _field(document, *path) != value:
            raise InputError(f"application {'.'.join(path)} does not match the request")
    if document["spec"].get("sources"):
        raise InputError("applications with multiple sources are not supported")
    parameters = _rows(_field(document, "spec", "source", "helm", "parameters"), "Helm parameters")
    return {
        "deployment_revision": _text(
            _field(document, "status", "sync", "revision"), COMMIT_ID, "status.sync.revision"
        ),
        "sync_status": _text(_field(document, "status", "sync", "status"), _SYNC_STATUS, "status.sync.status"),
        "source_tag": _helm_parameter(parameters, config["parameter"], _TAG, "parameter"),
        "desired_digest": _helm_parameter(parameters, config["digest_parameter"], _DIGEST, "digest_parameter"),
        "desired_version": _helm_parameter(parameters, config["version_parameter"], _TAG, "version_parameter"),
    }


def _job_image(job: dict[str, Any], config: dict[str, str]) -> tuple[str, str | None] | None:
    """Return the tag and pinned digest of a delivery Job, or None for an unrelated Job."""
    name = _field(job, "metadata", "name")
    if not isinstance(name, str):
        raise InputError("Job metadata.name is malformed")
    if _field(job, "metadata", "namespace") != config["namespace"] or not name.startswith(config["job_prefix"]):
        return None
    containers = _rows(_field(job, "spec", "template", "spec", "containers"), "Job containers")
    images = [_field(row, "image") for row in containers if row.get("name") == config["container"]]
    if not images:
        return None
    if len(images) > 1 or not isinstance(images[0], str):
        raise InputError("Job container image is ambiguous or malformed")
    reference, pinned, digest = images[0].partition("@")
    repository = config["image_repository"]
    if reference != repository and not reference.startswith(f"{repository}:"):
        return None
    # An untagged image could be the newest delivery; skipping it would report an older one.
    tag = _text(reference[len(repository) + 1 :], _TAG, "Job image tag")
    if name != config["job_prefix"] + tag:
        raise InputError("Ambiguous Job name and version")
    return tag, _text(digest, _DIGEST, "Job image digest") if pinned else None


def _job_status(status: Any) -> str:
    if not isinstance(status, dict):
        raise InputError("Job status is malformed")
    states: dict[str, set[str]] = {"Complete": set(), "Failed": set()}
    for row in _rows(status.get("conditions") or [], "Job conditions"):
        kind = _field(row, "type")
        state = _field(row, "status")
        if not isinstance(kind, str) or state not in ("True", "False", "Unknown"):
            raise InputError("Job condition is malformed")
        if kind in states:
            states[kind].add(state)
    complete, failed = "True" in states["Complete"], "True" in states["Failed"]
    if complete and failed:
        return "unknown"
    if complete or failed:
        return "completed" if complete else "failed"
    return "unknown" if "Unknown" in states["Complete"] | states["Failed"] else "pending"


def _job_facts(document: dict[str, Any], config: dict[str, str]) -> dict[str, str | None]:
    if _field(document, "kind") not in ("List", "JobList"):
        raise InputError("kubectl did not return a Job list")
    metadata = document.get("metadata") or {}
    if not isinstance(metadata, dict) or metadata.get("continue"):
        raise InputError("the Job list is incomplete or malformed")
    matches = []
    for job in _rows(_field(document, "items"), "Job list items"):
        image = _job_image(job, config)
        if image is not None:
            created = _timestamp(_field(job, "metadata", "creationTimestamp"), "Job creationTimestamp")
            matches.append((created, image, job))
    if not matches:
        return {"observed_version": None, "observed_digest": None, "job_status": "unknown", "completed_at": None}
    latest = max(created for created, _, _ in matches)
    newest = [(image, job) for created, image, job in matches if created == latest]
    if len(newest) != 1:
        raise InputError("several matching Jobs share the latest creation time")
    (version, digest), job = newest[0]
    status = job.get("status") or {}
    outcome = _job_status(status)
    completed_at = None
    if outcome == "completed":
        completed_at = _rfc3339(_timestamp(_field(status, "completionTime"), "Job completionTime"))
    return {
        "observed_version": version,
        "observed_digest": digest,
        "job_status": outcome,
        "completed_at": completed_at,
    }


def collect(
    config: dict[str, str], run: Callable[..., Any] = subprocess.run, *, include_pods: bool = False,
) -> dict[str, str | None]:
    """Return the desired state and the latest delivery Job, or raise InputError.

    Without a matching Job, job_status is "unknown" and the observed fields are None.
    observed_digest is None when the Job image is not pinned by digest. completed_at is
    set only for completed Jobs. observed_at is taken after the last cluster read.
    """
    config = _checked_config(config)
    application = _kubectl_get(
        run, config["context"], config["argo_namespace"], "applications.argoproj.io", config["application"]
    )
    facts = _application_facts(application, config)
    jobs = _kubectl_get(run, config["context"], config["namespace"], "jobs.batch")
    facts.update(_job_facts(jobs, config))
    if include_pods:
        from .delivery_pods import runtime_digest

        facts["runtime_digest"] = None
        facts["job_uid"] = None
        if facts["job_status"] == "completed":
            name = config["job_prefix"] + facts["observed_version"]
            owners = [j["metadata"]["uid"] for j in jobs["items"] if j["metadata"]["name"] == name]
            if len(owners) != 1:
                raise InputError("Ambiguous Job identity")
            facts["job_uid"] = owners[0]
            pods = _kubectl_get(run, config["context"], config["namespace"], "pods", "-l", "job-name=" + name)
            facts["runtime_digest"] = runtime_digest(pods, config["namespace"], config["container"], owners[0])
    return {**facts, "observed_at": _rfc3339(datetime.now(UTC).replace(microsecond=0))}


__all__ = ["InputError", "collect"]
