"""The lines of a diff hunk without their secrets: line-preserving, judged on each side of the change."""

from __future__ import annotations

import re
from collections.abc import Sequence

from octryx_code_intelligence.diffs import DiffLine

from ...secret_text import REDACTED_SECRET
from ...stored_masking import redact_text
from ...stored_masking import redact_text as redacted_label
from ..knowledge.code.redaction import redact_repository_text

_KEY_BEGIN = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
_KEY_END = re.compile(r"-----END [A-Z0-9 ]*PRIVATE KEY-----")
# A hunk can start inside a key, so neither marker is in it: a full line of base64 is treated as key material.
_KEY_BODY = re.compile(r"[\s\"'+]*[A-Za-z0-9+/]{60,}={0,2}(?:\\n)?[\s\"',+\\]*")
_KEY_TAIL = re.compile(r"[\s\"'+]*[A-Za-z0-9+/]+={0,2}(?:\\n)?[\s\"',+\\]*")
_WORD = re.compile(r"[A-Z]?[a-z]{1,19}|[A-Z]{1,20}")
_GIT_HEADING_BYTES = 80  # git cuts a longer heading


def _hide_key_fragments(lines: list[str]) -> None:
    for index, line in enumerate(lines):
        if _KEY_BEGIN.search(line):
            break
        if _KEY_END.search(line):
            lines[: index + 1] = [REDACTED_SECRET] * (index + 1)
            break
    in_body = False
    for index, line in enumerate(lines):
        in_body = bool(_KEY_BODY.fullmatch(line)) or (in_body and bool(_KEY_TAIL.fullmatch(line)))
        if in_body:
            lines[index] = REDACTED_SECRET


def _side(lines: list[str], path: str | None) -> list[str]:
    if not lines:
        return []
    prepared = list(lines)
    _hide_key_fragments(prepared)
    return [redact_text(line) for line in redact_repository_text("\n".join(prepared), path).text.split("\n")]


def redacted_lines(lines: Sequence[DiffLine], *, old_path: str | None, new_path: str | None) -> list[str]:
    # Each side on its own: interleaved, a removed END marker would end the redaction of an added key.
    result: list[str | None] = [None] * len(lines)
    for absent, path in (("added", old_path), ("removed", new_path)):
        members = [index for index, line in enumerate(lines) if line.kind != absent]
        for index, text in zip(members, _side([lines[item].text for item in members], path), strict=True):
            # A context line is on both sides; when they disagree nothing of it is shown.
            result[index] = text if result[index] in (None, text) else REDACTED_SECRET
    return [text or "" for text in result]


def redacted_hunk(
    heading: str, lines: Sequence[DiffLine], *, old_path: str | None, new_path: str | None
) -> tuple[str, list[str]]:
    # The heading is a line of the file from above the hunk, so it is judged with the lines, on both sides.
    if len(heading.encode("utf-8", "replace")) >= _GIT_HEADING_BYTES:
        # The last word may be the start of a secret that is no longer recognizable.
        heading = " ".join(heading.split()[:-1])
    opens_key = bool(_KEY_BEGIN.search(heading))
    if not heading or opens_key:
        # The key may have ended above the hunk, so its marker must not hide the lines.
        return REDACTED_SECRET if opens_key else "", redacted_lines(lines, old_path=old_path, new_path=new_path)
    first, *texts = redacted_lines(
        [DiffLine("context", None, None, heading), *lines], old_path=old_path, new_path=new_path)
    # The last line of a key is short, and nothing next to it says what it is.
    bare = _KEY_TAIL.fullmatch(heading) and not _WORD.fullmatch(heading)
    return REDACTED_SECRET if bare else first, texts


__all__ = ["redacted_hunk", "redacted_label", "redacted_lines"]
