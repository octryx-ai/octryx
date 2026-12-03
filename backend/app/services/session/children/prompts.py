"""What a child session's turn is asked."""

from __future__ import annotations

from typing import Any

REPORT_INSTRUCTION = ("\n\nYou are a child session another session started for this task. Work only on it. End with a "
                      "short report of what you did and found.")


def child_prompt(task: dict[str, Any]) -> str:
    paths = [str(path) for path in task.get("paths") or []]
    scope = (f"\n\nYou may change only files matching: {', '.join(paths)}. Your shell reads and runs the "
             "Workspace's tests; it writes nothing." if paths else "")
    return str(task.get("prompt") or "") + scope + REPORT_INSTRUCTION


__all__ = ["REPORT_INSTRUCTION", "child_prompt"]
