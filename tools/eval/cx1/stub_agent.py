"""A stand-in for `claude -p` that exercises the harness without a model: it reads the files the prompt names, else
searches the task's title words, then edits the first file it read. Its numbers measure nothing."""

from __future__ import annotations

import json
import re
from pathlib import Path

NAMED = re.compile(r"(?<![\w/.-])((?:[\w.-]+/)+[\w.-]+\.(?:py|pyi|ts|tsx|js|jsx|mjs|cjs))")
WORD = re.compile(r"[A-Za-z]{5,}")
MAX_READS = 3


def _tool(name: str, data: dict) -> str:
    return json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": data}]}})


def run(prompt: str, worktree: Path, log: Path) -> None:
    named = [path for path in dict.fromkeys(NAMED.findall(prompt)) if (worktree / path).is_file()][:MAX_READS]
    title = next((line[len("Task: "):] for line in prompt.splitlines() if line.startswith("Task: ")), "")
    lines = [_tool("Read", {"file_path": path}) for path in named]
    if not named:
        lines += [_tool("Grep", {"pattern": word}) for word in WORD.findall(title)[:MAX_READS]]
    if named:
        lines.append(_tool("Edit", {"file_path": named[0], "old_string": "", "new_string": ""}))
    lines.append(json.dumps({"type": "result", "num_turns": len(lines), "duration_ms": 0,
                             "usage": {"input_tokens": len(prompt) // 4, "output_tokens": 0}}))
    log.write_text("\n".join(lines) + "\n", encoding="utf-8")
