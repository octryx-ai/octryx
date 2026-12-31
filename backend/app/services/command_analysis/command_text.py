"""One command as its text and its words, for a shell string and an argv list alike."""

from __future__ import annotations

import shlex


def _shell_tokens(command: str) -> list[str]:
    try:
        return shlex.split(command)
    except ValueError:
        return command.strip().split()


def command_text_and_tokens(command: str | list[str]) -> tuple[str, list[str]]:
    if isinstance(command, list):
        return " ".join(str(part) for part in command), [str(part) for part in command]
    text = str(command or "").strip()
    return text, _shell_tokens(text)


__all__ = ["command_text_and_tokens"]
