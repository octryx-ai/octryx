"""Real repositories, records and runs for the test_change_view* modules."""

from __future__ import annotations

import os
import subprocess
import uuid
from pathlib import Path

from app.models import CodeRepository, WorkflowRun


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
                          env={**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
                               "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}).stdout.strip()


def write_files(root: Path, files: dict[str, str | bytes | None]) -> None:
    for name, content in files.items():
        path = root / name
        if content is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())


def commit(root: Path, files: dict[str, str | bytes | None]) -> str:
    write_files(root, files)
    git(root, "add", "-A", "-f")
    git(root, "commit", "-q", "-m", "change")
    return git(root, "rev-parse", "HEAD")


def checkout(managed: Path, path: str, files: dict[str, str | bytes | None]) -> tuple[Path, str]:
    root = managed / "session" / path.replace("/", "-")
    root.mkdir(parents=True)
    git(root, "init", "-q", "-b", "main")
    git(root, "remote", "add", "origin", f"https://github.com/{path}.git")
    return root, commit(root, files)


async def repository(db, project_id: str, path: str, *, read: bool = True) -> CodeRepository:
    record = CodeRepository(id=str(uuid.uuid4()), project_id=project_id, name=path, provider="github",
                            repo_root=f"/repositories/{path}", is_active=True,
                            config_json={"operation_policy": {"read": read}})
    db.add(record)
    await db.flush()
    return record


async def workflow_run(db, user_id: str, project_id: str, path: str, *, parent: WorkflowRun | None = None,
                       **context) -> WorkflowRun:
    run = WorkflowRun(project_id=project_id, workflow_kind="phased", workflow_key="change-view", title="Change",
                      repository=f"github:{path}", branch="feature/change", status="running",
                      requested_by=user_id, context=context, parent_run_id=parent.id if parent else None)
    db.add(run)
    await db.flush()
    return run


def device_change(base: str, patch: str, **extra) -> dict:
    return {"base": base, "patch": patch, "truncated": False, "base_unavailable": False, **extra}
