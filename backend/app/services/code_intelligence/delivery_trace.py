"""Read operator observations only for the authorized graph revisions."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
from collections.abc import Collection
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import select

from ...models import CodeGraphFile
from .delivery_live import read_trace
from .storage_runtime import _code_intelligence_root
from .work_item_changes import get_work_item_changes

Name = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")]
Commit = Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]
Digest = Annotated[str, Field(pattern=r"^sha256:[a-f0-9]{64}$")]
_MAX_BYTES = 1_048_576


class Link(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: Commit
    source_commit: Commit | None
    version: Name
    digest: Digest


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    workspace_id: Name
    source_repository: Name
    deployment_repository: Name
    source_revision: Commit
    deployment_revision: Commit
    environment: Name
    component: Name
    manifest: str = Field(max_length=1024, pattern=r"^[a-zA-Z0-9_.-]+(/[a-zA-Z0-9_.-]+)*$")
    desired_digest: Digest
    desired_version: Name
    observed_version: Name | None
    observed_digest: Digest | None
    runtime_digest: Digest | None
    job_uid: Name | None = None
    sync_status: Literal["Synced", "OutOfSync", "Unknown"]
    job_status: Literal["completed", "failed", "pending", "unknown"]
    observed_at: str
    completed_at: str | None
    links: list[Link] = Field(max_length=100)
    history_incomplete: bool

    @model_validator(mode="after")
    def validate_evidence(self):
        observed = datetime.fromisoformat(self.observed_at)
        if observed.tzinfo is None or ".." in self.manifest.split("/"):
            raise ValueError("Invalid observation")
        if self.runtime_digest and (self.job_status != "completed" or not self.completed_at):
            raise ValueError("A successful pod requires a completed Job")
        if self.completed_at:
            completed = datetime.fromisoformat(self.completed_at)
            if completed.tzinfo is None or completed > observed or self.job_status != "completed":
                raise ValueError("Invalid completion time")
        if self.source_repository == self.deployment_repository:
            raise ValueError("Distinct repositories required")
        return self


def _path(workspace: str) -> Path:
    from uuid import UUID

    return _code_intelligence_root() / "delivery-observations" / (str(UUID(workspace)) + ".json")


def _validate(raw: bytes, workspace: str) -> list[Observation]:
    if len(raw) > _MAX_BYTES:
        raise ValueError("Snapshot too large")
    records = json.loads(raw)
    if not isinstance(records, list) or len(records) > 100:
        raise ValueError("Expected at most 100 observations")
    rows = [Observation.model_validate(row) for row in records]
    keys = {(row.source_repository, row.deployment_repository, row.environment, row.component) for row in rows}
    if len(keys) != len(rows) or any(row.workspace_id != workspace for row in rows):
        raise ValueError("Duplicate or out-of-scope observation")
    return rows


def install_observations(workspace: str, raw: bytes) -> None:
    # Atomic operator-only replacement of a workspace's full observation set.
    _validate(raw, workspace)
    path = _path(workspace)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        try:
            handle.write(raw)
            handle.flush()
            os.replace(handle.name, path)
        finally:
            Path(handle.name).unlink(missing_ok=True)


def _read(workspace: str) -> list[Observation]:
    try:
        with _path(workspace).open("rb") as handle:
            return _validate(handle.read(_MAX_BYTES + 1), workspace)
    except (OSError, ValueError, ValidationError, RecursionError):
        return []


def observed_source_commits(workspace: str, repositories: Collection[str]) -> dict[str, set[str]]:
    targets: dict[str, set[str]] = {}
    for row in _read(workspace):
        if row.deployment_repository not in repositories or row.source_repository not in repositories:
            continue
        commits = targets.setdefault(row.source_repository, set())
        commits.update(link.source_commit for link in row.links
                       if link.source_commit and link.digest == row.desired_digest
                       and link.version == row.desired_version)
    return targets


async def get_delivery_trace(db, user, *, workspace_id: str, repository_ids: list[str], work_item_key: str) -> dict:
    # Call after checking workspace, work scope and all selected repository access policies.
    result = await get_work_item_changes(
        db, user, workspace_id=workspace_id, repository_ids=repository_ids, work_item_key=work_item_key,
    )
    traces = []
    result["delivery"] = traces
    result["delivery_status"] = "no_direct_commit"
    if not result["commits"]:
        return result
    graphs = {row["id"]: row for row in result["repositories"] if row.get("run_id") and row["state"] == "ready"}
    result["delivery_status"] = "no_matching_observation"
    for row in await asyncio.to_thread(_read, workspace_id):
        source, target = graphs.get(row.source_repository), graphs.get(row.deployment_repository)
        if not source or not target:
            continue
        commits = {c["commit"] for c in result["commits"] if c["repository"] == row.source_repository}
        if not commits:
            continue
        manifest = await db.scalar(select(CodeGraphFile).filter_by(
            run_id=target["run_id"], file_path=row.manifest, is_current=True, is_stale=False,
        ).limit(1))
        if not manifest:
            continue
        graph = source["revision"], target["revision"], manifest.file_hash
        trace = await asyncio.to_thread(read_trace, _path(workspace_id).parent, row, commits, graph)
        if trace and trace["status"] == "revision_mismatch":
            result["delivery_status"] = "revision_mismatch"
        elif trace:
            traces.append(trace)
    if traces:
        statuses = {t["status"] for t in traces}
        if (result["delivery_status"] == "revision_mismatch"
                or statuses & {"snapshot_changed", "watch_unavailable"}
                or ("stale" in statuses and len(statuses) > 1)):
            result["delivery_status"] = "partial"
        else:
            result["delivery_status"] = "historical" if statuses == {"stale"} else "available"
    return result


if __name__ == "__main__":
    import sys

    install_observations(sys.argv[1], sys.stdin.buffer.read(_MAX_BYTES + 1))
