"""How a phase's project config names the run's working copy, and which stored code index that leaves readable."""

from __future__ import annotations

from typing import Any

RUN_WORKING_COPY_KEY = "run_working_copy"
RUN_BASE_SHA_KEY = "run_base_sha"


def run_copy_trace_fields(project_config: dict[str, Any] | None) -> dict[str, Any]:
    config = project_config if isinstance(project_config, dict) else {}
    if not config.get(RUN_WORKING_COPY_KEY):
        return {}
    return {RUN_WORKING_COPY_KEY: config[RUN_WORKING_COPY_KEY], RUN_BASE_SHA_KEY: config.get(RUN_BASE_SHA_KEY)}


def code_index_repository_id(params: dict[str, Any], project_config: dict[str, Any] | None) -> str | None:
    # A stored index is built at another commit than the run's base, so a run's working copy never reads it.
    if (project_config or {}).get(RUN_WORKING_COPY_KEY):
        return None
    return str(params.get("repository_id") or "").strip() or None


__all__ = ["RUN_BASE_SHA_KEY", "RUN_WORKING_COPY_KEY", "code_index_repository_id", "run_copy_trace_fields"]
