"""The Server pushes a device run's work in progress (``octryx-wip/<run id>``) from the change the device reported."""

from __future__ import annotations

import os
import re
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkflowRun
from . import safe_git
from .execution_authority import ACCESS_REVOKED, requester_may_act
from .platform.write_hold import HELD_CODE, run_writes_held
from .wip_remote import remote_git

PREFIX = "octryx-wip"
_SHA = re.compile(r"^[0-9a-f]{40}$")


def wip_branch(run_id: str) -> str:
    return f"{PREFIX}/{re.sub(r'[^A-Za-z0-9._-]', '-', run_id).strip('-.')[:60] or 'x'}"


async def _out(root: Path, *args: str, env: dict[str, str] | None = None, stdin: bytes | None = None) -> str:
    code, out, _err = await safe_git.git(root, *args, env=env, stdin=stdin)
    return out.strip() if code == 0 else ""


async def _remote_tip(root, branch, env):
    ref = f"refs/heads/{branch}"
    code, out, _ = await remote_git(root, "ls-remote", "--exit-code", "origin", ref, env=env)
    if code == 2:
        return ""
    sha, _, name = out.strip().partition("\t")
    return sha if code == 0 and name == ref and _SHA.fullmatch(sha) else None


async def _fetched(root: Path, branch: str, sha: str, env: dict[str, str] | None) -> bool:
    local = f"refs/{branch}"
    code, _, _ = await remote_git(root, "fetch", "--no-tags", "--quiet", "origin",
                                  f"+refs/heads/{branch}:{local}", env=env)
    return code == 0 and sha == await _out(root, "rev-parse", "--verify", "--quiet", local)


async def _after_failed_push(root: Path, branch: str, commit: str, tree: str, error: str,
                             env: dict[str, str] | None) -> dict[str, Any]:
    # The answer can be lost after the write, or an earlier attempt landed first: the remote decides, not the exit code.
    tip = await _remote_tip(root, branch, env)
    if tip == commit:
        return {"state": "pushed", "branch": branch, "sha": commit}
    if tip and await _fetched(root, branch, tip, env) and tree == await _out(root, "rev-parse", f"{tip}^{{tree}}"):
        return {"state": "unchanged", "branch": branch, "sha": tip}
    if "auth" in error.lower():
        reason = "push_auth_failed"
    else:
        reason = "push_unconfirmed" if tip is None else "push_refused"
    return {"state": "failed", "branch": branch, "reason": reason}


async def build_and_push(root: Path, run_id: str, base: str, patch: str,
                         git_env: dict[str, str] | None,
                         may_push: Callable[[], Awaitable[bool]] | None = None) -> dict[str, Any]:
    branch = wip_branch(run_id)
    if not _SHA.match(base) or not patch.strip():
        return {"state": "failed", "branch": branch, "reason": "no_change"}
    previous = await _remote_tip(root, branch, git_env)
    if previous is None:
        return {"state": "failed", "branch": branch, "reason": "remote_unavailable"}
    if previous and not await _fetched(root, branch, previous, git_env):
        return {"state": "failed", "branch": branch, "reason": "remote_changed"}
    with tempfile.TemporaryDirectory(prefix="octryx-wip-index-") as folder:
        index = {**(git_env or os.environ), "GIT_INDEX_FILE": str(Path(folder) / "index")}
        if not await _out(root, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}"):
            return {"state": "failed", "branch": branch, "reason": "base_unavailable"}
        await safe_git.git(root, "read-tree", base, env=index)
        code, _out_text, error = await safe_git.git(root, "apply", "--cached", "--binary", "--whitespace=nowarn", "-",
                                                    env=index, stdin=patch.encode())
        if code != 0:
            return {"state": "failed", "branch": branch, "reason": "patch_does_not_apply",
                    "detail": (error.strip().splitlines() or [""])[-1][:200]}
        tree = await _out(root, "write-tree", env=index)
    if not tree:
        return {"state": "failed", "branch": branch, "reason": "git_failed"}
    if _SHA.match(previous) and tree == await _out(root, "rev-parse", f"{previous}^{{tree}}"):
        return {"state": "unchanged", "branch": branch, "sha": previous}
    parent = previous if _SHA.match(previous) else base
    commit = await _out(root, "commit-tree", tree, "-p", parent, "-m", f"WIP of workflow run {run_id}")
    if not _SHA.match(commit):
        return {"state": "failed", "branch": branch, "reason": "git_failed"}
    if may_push is not None and not await may_push():  # the reads above can take minutes
        return {"state": "failed", "branch": branch, "reason": ACCESS_REVOKED}
    code, _push_out, error = await remote_git(root, "push", "--no-verify", "--no-follow-tags", "--quiet", "origin",
                                              f"{commit}:refs/heads/{branch}", env=git_env)
    if code != 0:
        return await _after_failed_push(root, branch, commit, tree, error, git_env)
    return {"state": "pushed", "branch": branch, "sha": commit}


def _push_authority(db: AsyncSession, run: WorkflowRun, *, release: bool) -> Callable[[], Awaitable[bool]]:
    async def may_push() -> bool:
        await db.refresh(run, ["requested_by", "project_id"])  # a hand-over during the remote reads
        allowed = await requester_may_act(db, run)
        if release:
            await db.commit()
        return allowed

    return may_push


async def push_from_device_change(db: AsyncSession, run: WorkflowRun, *,
                                  release: bool = False) -> dict[str, Any] | None:
    # ``release``: the caller has written nothing yet, so its transaction ends before the push waits for the remote.
    from .workspace.origin_auth import origin_git_env

    context = dict(run.context or {})
    change = dict(context.get("device_change") or {})
    local_path = str(context.get("local_path") or "")
    patch = str(change.get("patch") or "")
    if change.get("base_unavailable") or change.get("truncated") or not patch.strip() or not local_path:
        return None
    root = Path(local_path)
    if not (root / ".git").exists():
        return None
    if await run_writes_held(db, run):  # the change stays on the run; the next turn's push carries it
        return {"state": "failed", "branch": wip_branch(run.id), "reason": HELD_CODE}
    if not await requester_may_act(db, run):
        return {"state": "failed", "branch": wip_branch(run.id), "reason": ACCESS_REVOKED}
    base = str(change.get("base") or context.get("base_sha") or "")
    run_id, git_env = run.id, await origin_git_env(db, run, root)
    if release:
        await db.commit()
    return await build_and_push(root, run_id, base, patch, git_env, _push_authority(db, run, release=release))


__all__ = ["build_and_push", "push_from_device_change", "wip_branch"]
