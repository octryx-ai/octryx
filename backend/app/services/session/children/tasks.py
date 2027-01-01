"""The tasks a ``start_child_sessions`` call names: a title and a prompt each, checked before anything starts."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from ...session_contracts.child_limits import (
    MAX_PATH_PATTERN_CHARS,
    MAX_PATH_PATTERNS,
    MAX_PROMPT_CHARS,
    MAX_TASKS_PER_CALL,
    MAX_TITLE_CHARS,
    usd,
)


@dataclass(frozen=True, slots=True)
class ChildTask:
    title: str
    prompt: str
    budget_usd: Decimal | None = None
    read_only: bool = False
    paths: tuple[str, ...] = ()


class TaskError(ValueError):
    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(detail)
        self.reason = reason
        self.detail = detail


def parse_tasks(raw: Any) -> list[ChildTask]:
    if not isinstance(raw, list) or not raw:
        raise TaskError("tasks_missing", "tasks must be a non-empty list of {title, prompt}")
    if len(raw) > MAX_TASKS_PER_CALL:
        raise TaskError("too_many_tasks", f"at most {MAX_TASKS_PER_CALL} tasks per call")
    tasks = []
    for index, item in enumerate(raw):
        title = str(item.get("title") or "").strip() if isinstance(item, dict) else ""
        prompt = str(item.get("prompt") or "").strip() if isinstance(item, dict) else ""
        if not title or not prompt:
            raise TaskError("task_incomplete", f"task {index + 1} needs a title and a prompt")
        if len(title) > MAX_TITLE_CHARS or len(prompt) > MAX_PROMPT_CHARS:
            raise TaskError("task_too_long", f"task {index + 1}: title at most {MAX_TITLE_CHARS} characters, "
                                             f"prompt at most {MAX_PROMPT_CHARS}")
        budget = item.get("budget_usd")
        if budget is not None and usd(budget) is None:
            raise TaskError("budget_invalid", f"task {index + 1}: budget_usd must be a positive amount")
        read_only = item.get("read_only", False)
        if not isinstance(read_only, bool):
            raise TaskError("read_only_invalid", f"task {index + 1}: read_only must be true or false")
        paths = _paths(item.get("paths"), index)
        if paths and read_only:
            raise TaskError("paths_with_read_only", f"task {index + 1}: a read-only child changes nothing, so it "
                                                    "takes no paths")
        tasks.append(ChildTask(title, prompt, usd(budget) if budget is not None else None, read_only, paths))
    return tasks


def _paths(raw: Any, index: int) -> tuple[str, ...]:
    if raw is None:
        return ()
    detail = (f"task {index + 1}: paths must be 1 to {MAX_PATH_PATTERNS} patterns relative to the work folder, "
              f"each at most {MAX_PATH_PATTERN_CHARS} characters, without '..' and naming files (a folder is "
              "folder/*)")
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_PATH_PATTERNS:
        raise TaskError("paths_invalid", detail)
    patterns = []
    for item in raw:
        pattern = item.strip() if isinstance(item, str) else ""
        if (not pattern or len(pattern) > MAX_PATH_PATTERN_CHARS or pattern.startswith(("/", "~"))
                or pattern.endswith("/") or ".." in pattern.split("/")):
            raise TaskError("paths_invalid", detail)
        patterns.append(pattern.removeprefix("./"))
    return tuple(dict.fromkeys(patterns))


__all__ = ["ChildTask", "TaskError", "parse_tasks"]
