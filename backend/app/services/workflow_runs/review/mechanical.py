"""The platform's side of the mechanical change check: git reads the change, ``octryx_review.mechanical`` decides."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from octryx_review import mechanical as contract
from octryx_review.mechanical import WHITESPACE_FREE, same_python_tree

from .. import safe_git


@dataclass(frozen=True, slots=True)
class GitChangeSource:
    root: str | Path
    base: str
    head: str = ""

    async def _git(self, *args: str) -> str | None:
        code, out, _err = await safe_git.git(self.root, *args)
        return out if code == 0 else None

    async def _diff(self, *options: str, paths: tuple[str, ...]) -> str | None:
        return await self._git(*safe_git.DIFF, *options, self.base, self.head or "--cached", "--", *paths)

    async def exact_renames(self, old: str, path: str) -> frozenset[tuple[str, str]] | None:
        out = await self._diff("--name-status", "-z", "-M100%", paths=(old, path))
        return contract.exact_renames(out) if out is not None else None

    async def diff(self, path: str, *, ignore_whitespace: bool) -> str | None:
        options = ("-w", "--ignore-cr-at-eol", "--ignore-blank-lines") if ignore_whitespace else (
            "--ignore-cr-at-eol",)
        return await self._diff(*options, paths=(path,))

    async def before(self, path: str) -> str | None:
        return await self._git("show", f"{self.base}:{path}")

    async def after(self, path: str) -> str | None:
        return await self._git("show", f"{self.head}:{path}")  # without a head ``:path`` names the index


async def mechanical_reason(root: str | Path, base: str, path: str, *, old: str = "", head: str = "") -> str:
    return await contract.mechanical_reason(GitChangeSource(root, base, head), path, old=old)


async def verified_mechanical(run: Any, root: Path, base: str) -> list[tuple[str, str]]:
    claimed = [dict(item) for item in dict(run.context or {}).get("review_summarized_paths") or []
               if isinstance(item, dict) and item.get("path")]
    left_out: list[tuple[str, str]] = []
    for item in claimed[:500]:
        path, old = str(item["path"]), str(item.get("old") or "")
        reason = await mechanical_reason(root, base, path, old=old)
        if not reason:
            continue
        left_out.append((path, f"mechanical change ({reason}): {path}"))
        if old:
            left_out.append((old, f"renamed to {path}: {old}"))
    if claimed:
        run.context = {**dict(run.context or {}), "review_left_out": [path for path, _line in left_out]}
    return left_out


__all__ = ["WHITESPACE_FREE", "GitChangeSource", "mechanical_reason", "same_python_tree", "verified_mechanical"]
