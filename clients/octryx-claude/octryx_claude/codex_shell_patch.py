"""A Codex shell call that is exactly an ``apply_patch`` heredoc: Codex applies it itself, so it is decided per file."""

from __future__ import annotations

import posixpath
import re
import shlex
from dataclasses import dataclass

# The only form split: optionally one ``cd <folder> &&``, then ``apply_patch`` with a quoted heredoc delimiter, the
# patch, and the delimiter alone on the last line. A shell parses anything looser differently than a regex would;
# an unquoted folder keeps to the characters ``shlex.quote`` leaves bare (a "#" would start a comment).
_EXACT = re.compile(r"(?:cd (?P<folder>'[^']*'|\"[^\"]*\"|[A-Za-z0-9_@%+=:,./-]+) && )?apply_patch <<(?P<q>['\"])"
                    r"(?P<delim>[A-Za-z_]\w*)(?P=q)\n"
                    r"(?P<patch>\*\*\* Begin Patch\n.*\n\*\*\* End Patch)\n(?P=delim)\n?", re.DOTALL)
_LEADS = re.compile(r"\s*(?:cd\s+\S+\s*&&\s*)?apply_patch(?![\w.-])")
_MENTION = re.compile(r"(?<![\w./-])apply_patch(?![\w.-])")
_SHELLS = frozenset({"sh", "bash", "zsh", "dash"})
PATCH_ALONE = ("Run apply_patch as a call of its own: apply_patch <<'PATCH' ... PATCH, optionally after one "
               "'cd <folder> &&', nothing piped into it and no second apply_patch in the same call.")


@dataclass(frozen=True, slots=True)
class ShellPatch:
    patch: str
    folder: str  # where the patch applies, relative to the call's folder ("" = the call's own)


def _script(command: str) -> str:
    try:
        words = shlex.split(command)
    except ValueError:
        return command
    wrapped = len(words) == 3 and posixpath.basename(words[0]) in _SHELLS and words[1].startswith("-") \
        and "c" in words[1]
    return words[2] if wrapped else command


def runs_apply_patch(command: str) -> bool:
    return bool(_MENTION.search(str(command or "")))


def leads_with_apply_patch(command: str) -> bool:
    return bool(_LEADS.match(_script(str(command or ""))))


def split_shell_patch(command: str) -> ShellPatch | None:
    match = _EXACT.fullmatch(_script(str(command or "")))
    if match is None:
        return None
    # bash ends the heredoc at the first line that is exactly the delimiter: an earlier one leaves the rest as shell.
    if re.search(rf"^{re.escape(match['delim'])}$", match["patch"], re.MULTILINE):
        return None
    folder = match["folder"] or ""
    if folder[:1] in ("'", '"'):
        folder = folder[1:-1]
    # The shell expands these before cd moves and follows a symlink before "..": the hooks cannot place the patch.
    if folder.startswith(("~", "-")) or any(mark in folder for mark in "$`\\") or ".." in folder.split("/"):
        return None
    return ShellPatch(match["patch"], folder)


__all__ = ["PATCH_ALONE", "ShellPatch", "leads_with_apply_patch", "runs_apply_patch", "split_shell_patch"]
