"""The grammar of ``@octryx`` comments, for the bot that acts on them and for readers that must tell them apart."""

from __future__ import annotations

import re
from dataclasses import dataclass

REVIEW_FULL, PAUSE, RESUME, EXPLAIN, IGNORE, HELP = "review full", "pause", "resume", "explain", "ignore", "help"
FIX, WRITE_TESTS = "fix", "write tests"
_LINE = re.compile(r"^[ \t>]*@octryx\b[ \t]*(.*)$", re.IGNORECASE | re.MULTILINE)


@dataclass(frozen=True, slots=True)
class Command:
    name: str
    args: str = ""


def parse_command(body: str) -> Command | None:
    match = _LINE.search(body or "")
    if match is None:
        return None
    words = match.group(1).strip()
    lowered = words.lower()
    for name in (REVIEW_FULL, PAUSE, RESUME, EXPLAIN, IGNORE, WRITE_TESTS, FIX):
        if lowered == name or lowered.startswith(f"{name} "):
            return Command(name, words[len(name):].strip())
    return Command(HELP, words)


__all__ = ["EXPLAIN", "FIX", "HELP", "IGNORE", "PAUSE", "RESUME", "REVIEW_FULL", "WRITE_TESTS", "Command",
           "parse_command"]
