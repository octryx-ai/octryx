"""Filling an empty workspace directory that cannot be replaced, such as a mount point: every entry is created new, and
a failure takes back only the entries created here."""

from __future__ import annotations

import os
import shutil
import stat
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
_NEW_FILE = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW


# Opened step by step from the root, so a directory swapped for a symlink is refused instead of followed.
@contextmanager
def _parent_directory(root_fd: int, relative: Path) -> Iterator[int]:
    current = os.dup(root_fd)
    try:
        for part in relative.parent.parts:
            following = os.open(part, _DIRECTORY, dir_fd=current)
            os.close(current)
            current = following
        yield current
    finally:
        os.close(current)


def _identity(state: os.stat_result) -> tuple[int, ...]:
    if stat.S_ISDIR(state.st_mode):
        return state.st_dev, state.st_ino
    return state.st_dev, state.st_ino, state.st_size, state.st_mtime_ns


def _create_entry(source: Path, relative: Path, root_fd: int, created: dict[Path, tuple[int, ...]]) -> None:
    with _parent_directory(root_fd, relative) as parent:
        if source.is_dir():
            os.mkdir(relative.name, dir_fd=parent)
            created[relative] = _identity(os.stat(relative.name, dir_fd=parent, follow_symlinks=False))
            return
        target = os.open(relative.name, _NEW_FILE, 0o666, dir_fd=parent)
        try:
            with source.open("rb") as content, os.fdopen(target, "wb", closefd=False) as sink:
                shutil.copyfileobj(content, sink)
        finally:
            created[relative] = _identity(os.fstat(target))  # a partly written file is taken back as well
            os.close(target)


# An entry somebody else changed or replaced since, and a directory holding somebody else's files, stay.
def _remove_created(root_fd: int, created: dict[Path, tuple[int, ...]]) -> None:
    for relative, identity in reversed(created.items()):
        with suppress(OSError), _parent_directory(root_fd, relative) as parent:
            state = os.stat(relative.name, dir_fd=parent, follow_symlinks=False)
            if _identity(state) != identity:
                continue
            if stat.S_ISDIR(state.st_mode):
                os.rmdir(relative.name, dir_fd=parent)
            else:
                os.unlink(relative.name, dir_fd=parent)


def fill_empty_root(staging: Path, root: Path) -> bool:
    root_fd = os.open(root, _DIRECTORY)
    try:
        if os.listdir(root_fd):
            return False
        created: dict[Path, tuple[int, ...]] = {}
        try:
            for source in sorted(staging.rglob("*")):  # a directory sorts before its content
                _create_entry(source, source.relative_to(staging), root_fd, created)
        except BaseException as exc:  # an interrupt must not leave a partial workspace behind either
            _remove_created(root_fd, created)
            if isinstance(exc, FileExistsError) and os.listdir(root_fd):
                return False  # local content arrived in the meantime
            raise
        return True
    finally:
        os.close(root_fd)


__all__ = ["fill_empty_root"]
