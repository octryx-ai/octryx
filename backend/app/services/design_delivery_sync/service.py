"""Canonical service surface for design delivery synchronization."""

from __future__ import annotations

import sys
from collections.abc import Mapping
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from .project_workflow import load_project_workflow
from .runners import (
    sync_checkpoint_traceability_impl,
    sync_release_traceability_impl,
)
from .sources import FetchFn, delivery_sources, source_attribute


def _normalize_text(value: Any) -> str:
    return " ".join(str(value or "").lower().replace("-", " ").replace("_", " ").split())


def _resolved_fetchers(fetchers: Mapping[str, FetchFn] | None) -> dict[str, FetchFn]:
    # Resolve at call time so monkeypatched module attributes take effect.
    names = [fetch.__name__ for source in delivery_sources().values() for fetch in source.fetchers.values()]
    return {name: (fetchers or {}).get(name) or getattr(sys.modules[__name__], name) for name in names}


async def sync_release_traceability(
    db: AsyncSession,
    *,
    project_id: str,
    limit_per_repository: int = 30,
    fetchers: Mapping[str, FetchFn] | None = None,
) -> dict[str, Any]:
    result = await run_design_trace_sync_workflow(
        db,
        project_id=project_id,
        workflow_id="releases",
        limit_per_repository=limit_per_repository,
        fetchers=fetchers,
    )
    result["release_candidates"] = result.get("candidate_count", 0)
    return result


async def sync_checkpoint_traceability(
    db: AsyncSession,
    *,
    project_id: str,
    limit_per_repository: int = 30,
    fetchers: Mapping[str, FetchFn] | None = None,
) -> dict[str, Any]:
    result = await run_design_trace_sync_workflow(
        db,
        project_id=project_id,
        workflow_id="checkpoints",
        limit_per_repository=limit_per_repository,
        fetchers=fetchers,
    )
    result["checkpoint_candidates"] = result.get("candidate_count", 0)
    return result


async def run_design_trace_sync_workflow(
    db: AsyncSession,
    *,
    project_id: str,
    workflow_id: str,
    limit_per_repository: int | None = None,
    fetchers: Mapping[str, FetchFn] | None = None,
) -> dict[str, Any]:
    """Run one workflow. ``fetchers`` replaces installed fetch functions by name, for this call only."""
    workflow = await load_project_workflow(db, project_id=project_id, workflow_id=workflow_id)
    effective_limit = max(1, min(int(limit_per_repository or workflow.get("limit_per_repository") or 30), 100))
    mode = str(workflow.get("mode") or "auto_link").strip().lower()
    result = await _run_source_kind(
        db,
        str(workflow.get("source_kind") or ""),
        project_id=project_id,
        limit_per_repository=effective_limit,
        mode=mode,
        workflow=workflow,
        fetchers=_resolved_fetchers(fetchers),
    )
    result["workflow"] = workflow
    result["workflow_id"] = workflow_id
    result["mode"] = mode
    result["limit_per_repository"] = effective_limit
    return result


async def _run_source_kind(
    db: AsyncSession,
    source_kind: str,
    *,
    project_id: str,
    limit_per_repository: int,
    mode: str,
    workflow: dict[str, Any],
    fetchers: Mapping[str, FetchFn],
) -> dict[str, Any]:
    runners = {
        "release": sync_release_traceability_impl,
        "checkpoint": sync_checkpoint_traceability_impl,
    }
    runner = runners.get(source_kind)
    if runner is None:
        raise ValueError("Unsupported trace sync source kind")
    return await runner(
        db,
        project_id=project_id,
        limit_per_repository=limit_per_repository,
        providers=list(workflow["providers"]),
        mode=mode,
        match_rules=list(workflow.get("match_rules") or []),
        normalize_text=_normalize_text,
        fetchers=fetchers,
    )


__getattr__ = source_attribute


__all__ = [
    "_normalize_text",
    "run_design_trace_sync_workflow",
    "sync_checkpoint_traceability",
    "sync_release_traceability",
]
