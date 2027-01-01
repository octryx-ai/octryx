"""Which recorded evidence proves a run's change: its pushed commits, else the patch its device reported."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkflowRun
from . import safe_git
from .change_view_access import proven_working_copy
from .change_view_files import ChangedFile, files_of_patch
from .change_view_git import FULL_SHA, read_commits

STATE_AVAILABLE = "available"
STATE_UNAVAILABLE = "unavailable"
SOURCE_COMMITS = "commits"
SOURCE_DEVICE_PATCH = "device_patch"

REASON_NO_BASE = "base_not_recorded"
REASON_NO_CHANGE = "change_not_recorded"
REASON_NO_COPY = "working_copy_unavailable"
REASON_HEAD_INVALID = "head_not_a_commit_id"
REASON_PATCH_BASE = "device_patch_other_base"
REASON_PATCH_CUT = "device_patch_truncated"
REASON_PATCH_LARGE = "device_patch_too_large"
REASON_PATCH_UNREADABLE = "device_patch_unreadable"

UNCERTAIN_DEVICE_REPORTED = "reported_by_device"
UNCERTAIN_HEAD_MISSING = "head_commit_not_recorded"
UNCERTAIN_HEAD_UNVERIFIED = "not_verified_against_recorded_head"
UNCERTAIN_PATCH_DIFFERS = "device_patch_differs_from_head"
UNCERTAIN_PATCH_NOT_COMPARED = "device_patch_not_compared_with_head"
UNCERTAIN_INCREMENTAL = "base_is_last_reviewed_head"

MAX_PATCH_CHARS = 8_000_000


@dataclass(frozen=True, slots=True)
class RunChange:
    state: str
    reason: str | None = None
    source: str | None = None
    base: str | None = None
    head: str | None = None
    recorded_head: str | None = None
    patch_digest: str | None = None  # only for the revision: a digest of unredacted text is never shown
    uncertainties: tuple[str, ...] = ()
    files: tuple[ChangedFile, ...] = ()


def has_change_record(run: WorkflowRun) -> bool:
    context = dict(run.context or {})
    return any(context.get(key) for key in ("base_sha", "head_sha", "device_change"))


def _device_patch(context: dict[str, Any], base: str) -> tuple[str | None, str]:
    change = context.get("device_change")
    if not isinstance(change, dict) or not isinstance(change.get("patch"), str):
        return None, REASON_NO_CHANGE
    if change.get("base_unavailable") or str(change.get("base") or "") != base:
        return None, REASON_PATCH_BASE
    if change.get("truncated"):
        return None, REASON_PATCH_CUT
    if len(change["patch"]) > MAX_PATCH_CHARS:
        return None, REASON_PATCH_LARGE
    return change["patch"], ""


async def _patch_uncertainty(root: Path, base: str, head: str, patch: str | None, refused: str) -> tuple[str, ...]:
    if patch is None:
        # A device change that cannot be read may still be newer than the pushed commit.
        return () if refused == REASON_NO_CHANGE else (UNCERTAIN_PATCH_NOT_COMPARED,)
    reported = (await safe_git.patch_tree(root, base, patch) if patch.strip()
                else await safe_git.tree_of(root, base))
    pushed = await safe_git.tree_of(root, head)
    if not reported or not pushed:
        return (UNCERTAIN_PATCH_NOT_COMPARED,)
    return () if reported == pushed else (UNCERTAIN_PATCH_DIFFERS,)


async def recorded_change(db: AsyncSession, run: WorkflowRun) -> RunChange:
    context = dict(run.context or {})
    base, head = str(context.get("base_sha") or ""), str(context.get("head_sha") or "")
    if not FULL_SHA.fullmatch(base):
        return RunChange(STATE_UNAVAILABLE, REASON_NO_BASE)
    if head and not FULL_SHA.fullmatch(head):
        return RunChange(STATE_UNAVAILABLE, REASON_HEAD_INVALID, base=base)
    merge_base = str(dict(context.get("pr_review") or {}).get("merge_base") or "")
    notes = (UNCERTAIN_INCREMENTAL,) if merge_base and merge_base != base else ()
    patch, reason = _device_patch(context, base)
    if head:
        root = await proven_working_copy(db, run)
        files, git_reason = await read_commits(root, base, head) if root is not None else (None, REASON_NO_COPY)
        if root is not None and files is not None:
            notes += await _patch_uncertainty(root, base, head, patch, reason)
            return RunChange(STATE_AVAILABLE, None, SOURCE_COMMITS, base, head, head, None, notes, tuple(files))
        reason = git_reason
    if patch is None:
        return RunChange(STATE_UNAVAILABLE, reason, base=base, recorded_head=head or None)
    parsed = await asyncio.to_thread(files_of_patch, patch)
    if parsed is None:
        return RunChange(STATE_UNAVAILABLE, REASON_PATCH_UNREADABLE, base=base, recorded_head=head or None)
    notes += (UNCERTAIN_DEVICE_REPORTED, UNCERTAIN_HEAD_UNVERIFIED if head else UNCERTAIN_HEAD_MISSING)
    digest = sha256(patch.encode("utf-8", "surrogatepass")).hexdigest()
    return RunChange(STATE_AVAILABLE, None, SOURCE_DEVICE_PATCH, base, None, head or None, digest, notes,
                     tuple(parsed))


__all__ = ["SOURCE_COMMITS", "SOURCE_DEVICE_PATCH", "STATE_AVAILABLE", "STATE_UNAVAILABLE", "RunChange",
           "has_change_record", "recorded_change"]
