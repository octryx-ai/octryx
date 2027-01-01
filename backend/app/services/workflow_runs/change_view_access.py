"""Which repositories of a run a person may see the change of, and the working copy that provably holds one."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import CodeRepository, User, WorkflowRun
from ...models.project.knowledge_source_sync import KnowledgeSourceConnector
from ..project_resource_policy import repository_operation_policy
from ..repository_identity import (
    SNAPSHOT_PROVIDER,
    RepoRef,
    central_source_id,
    parse_repository,
    record_path,
    run_reference,
)
from . import safe_git
from .access import require_run, run_access
from .sub_workflows import MAX_SUB_WORKFLOW_DEPTH

MAX_RUNS = 20


@dataclass(slots=True)
class RunRepository:
    record: CodeRepository
    reference: str
    runs: list[WorkflowRun] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class RunRepositories:
    by_id: dict[str, RunRepository]
    complete: bool  # False: the run has more sub-runs than are read


async def _run_tree(db: AsyncSession, root: WorkflowRun, user: User) -> tuple[list[WorkflowRun], bool]:
    # A sub-run may work in another repository or Workspace: each one is authorized on its own.
    runs, level = [root], [root.id]
    for _depth in range(MAX_SUB_WORKFLOW_DEPTH):
        left = MAX_RUNS - len(runs)
        children = (await db.execute(
            select(WorkflowRun).where(WorkflowRun.parent_run_id.in_(level))
            .order_by(WorkflowRun.created_at, WorkflowRun.id).limit(left + 1))).scalars().all()
        visible = [child for child in children[:left] if await run_access(db, child, user) != "none"]
        runs += visible
        if len(children) > left:
            return runs, False
        level = [child.id for child in visible]
        if not level:
            break
    return runs, True


def _remote_path(record: CodeRepository) -> str:
    path = urlsplit(str(record.remote_url or "")).path.strip("/").lower().removesuffix(".git")
    return path.removeprefix("scm/")


async def _names(db: AsyncSession, record: CodeRepository, ref: RepoRef) -> bool:
    wanted = ref.path.lower()
    if record.provider == ref.provider:
        return wanted in (record_path(record.name), _remote_path(record))
    # A snapshot record names no provider of its own: its registered source in the same Workspace does.
    source_id = central_source_id(record.config_json if isinstance(record.config_json, dict) else {})
    source = await db.get(KnowledgeSourceConnector, source_id) if source_id else None
    if source is None or source.project_id != record.project_id:
        return False
    found = parse_repository(run_reference(record.name, record.provider, source_scope=source.scope,
                                           source_key=source.connector_key))
    return found is not None and (found.provider, found.path.lower()) == (ref.provider, wanted)


async def _readable_records(db: AsyncSession, run: WorkflowRun) -> list[CodeRepository]:
    ref = parse_repository(run.repository)
    if ref is None or not run.project_id:
        return []
    rows = (await db.execute(select(CodeRepository).where(
        CodeRepository.project_id == run.project_id, CodeRepository.is_active.is_(True),
        CodeRepository.provider.in_((ref.provider, SNAPSHOT_PROVIDER))).order_by(CodeRepository.id))).scalars().all()
    records = [row for row in rows if await _names(db, row, ref)]
    # Two records of one repository: a second one never opens what the first one closes.
    return records if all(repository_operation_policy(row)["read"] for row in records) else []


async def run_repositories(db: AsyncSession, run_id: str, user: User) -> RunRepositories:
    root = await require_run(db, run_id, user)
    runs, complete = await _run_tree(db, root, user)
    found: dict[str, RunRepository] = {}
    for run in runs:
        for record in await _readable_records(db, run):
            entry = found.setdefault(record.id, RunRepository(record, str(run.repository)))
            entry.runs.append(run)
    return RunRepositories(found, complete)


async def proven_working_copy(db: AsyncSession, run: WorkflowRun) -> Path | None:
    from ..knowledge.sources.repository_snapshot.remote import RemoteRefusedError, parse_remote
    from ..session_workspace.workspace import get_session_workspace_base_dir
    from .repository_root import run_repository_refusal

    declared = str(dict(run.context or {}).get("local_path") or "")
    if not declared or parse_repository(run.repository) is None:
        return None
    root, managed = Path(declared).resolve(), await get_session_workspace_base_dir(db)
    git_dir = root / ".git"
    # An agent writes this folder: a ``.git`` file or link could point at any other repository of the server.
    if managed not in root.parents or git_dir.is_symlink() or not git_dir.is_dir():
        return None
    code, found, _err = await safe_git.git(root, "rev-parse", "--absolute-git-dir")
    if code != 0 or Path(found.strip()).resolve() != git_dir:
        return None
    code, url, _err = await safe_git.git(root, "remote", "get-url", "origin")
    if code != 0:
        return None
    try:
        refused = await run_repository_refusal(db, run, parse_remote(url.strip()))
    except RemoteRefusedError:
        return None
    return root if refused is None else None


__all__ = ["RunRepositories", "RunRepository", "proven_working_copy", "run_repositories"]
