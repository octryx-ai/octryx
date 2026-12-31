"""Parse a unified git diff into file changes with old and new line spans."""

from __future__ import annotations

import re

from .change_model import FileChange, HunkBody, Notes

_HUNK = re.compile(r"@@ -([0-9]{1,10})(?:,([0-9]{1,10}))? \+([0-9]{1,10})(?:,([0-9]{1,10}))? @@")
_PREFIX = re.compile(r"[abciow]/.")
_QUOTED = re.compile(r'"((?:[^"\\]|\\.)*)"')
_ESCAPE = re.compile(rb"\\([0-7]{1,3}|.)", re.DOTALL)
_ESCAPED_BYTES = {b"a": b"\a", b"b": b"\b", b"f": b"\f", b"n": b"\n", b"r": b"\r", b"t": b"\t", b"v": b"\v"}


def parse_diff(diff: str, notes: Notes, *, max_files: int) -> list[FileChange]:
    # Not splitlines(): form feeds and Unicode separators are content, not line ends.
    lines = diff.split("\n")
    if not lines[-1]:
        lines.pop()
    files: list[FileChange] = []
    current: FileChange | None = None
    index = 0
    while index < len(lines):
        line = lines[index].rstrip("\r")
        index += 1
        is_pair = line.startswith("--- ") and index < len(lines) and lines[index].startswith("+++ ")
        opened: FileChange | None = None
        if line.startswith("diff --git "):
            old_path, new_path = _git_header_paths(line.removeprefix("diff --git "))
            opened = FileChange(old_path=old_path, new_path=new_path, git=True)
        elif line.startswith(("diff --cc ", "diff --combined ")):
            path = _clean_path(line.split(" ", 2)[2])
            opened = FileChange(old_path=path, new_path=path, git=True, combined=True)
        elif is_pair and (current is None or current.paired):
            opened = FileChange()
        if opened is not None:
            if len(files) >= max_files:
                notes.truncate(f"Diff changes more than {max_files} files; the remainder was ignored.")
                break
            files.append(opened)
            current = opened

        if is_pair and current is not None:
            _apply_path_pair(current, _clean_path(line[4:]), _clean_path(lines[index][4:]))
            index += 1
        elif line.startswith("@@ "):
            if current is None:
                notes.warn("A hunk without a file header was ignored.")
            index = _consume_hunk(lines, index, line, current or FileChange())
        elif line.startswith("@@@ ") and current is not None:
            current.combined = True
        elif current is not None and current.git and not current.paired:
            _apply_extended_header(current, line)
        elif line.startswith("Binary files ") and line.endswith(" differ"):
            notes.warn("A binary change without a git file header was ignored.")
    return files


def _consume_hunk(lines: list[str], index: int, header: str, change: FileChange) -> int:
    """Record the changed runs of one hunk and return the index after its body.

    The declared counts delimit the body, so removed text such as ``-- a/x`` is never
    mistaken for a file header.
    """
    match = _HUNK.match(header)
    if match is None:
        change.incomplete = True
        return index
    old_left = 1 if match[2] is None else int(match[2])
    new_left = 1 if match[4] is None else int(match[4])
    # A zero count names the line before the gap instead of the first line.
    old_line = run_old = int(match[1]) + (old_left == 0)
    new_line = run_new = int(match[3]) + (new_left == 0)
    hunk = HunkBody(old_line, new_line, header[match.end() :].strip(), [])
    first = index

    def close_run() -> None:
        if old_line > run_old or new_line > run_new:
            change.old_spans.append((run_old, old_line - 1))
            change.new_spans.append((run_new, new_line - 1))

    while old_left or new_left:
        marker = lines[index][:1] if index < len(lines) else None
        if marker == "-" and old_left:
            old_line += 1
            old_left -= 1
        elif marker == "+" and new_left:
            new_line += 1
            new_left -= 1
        elif marker in (" ", "", "\r") and old_left and new_left:
            close_run()
            old_line += 1
            new_line += 1
            old_left -= 1
            new_left -= 1
            run_old, run_new = old_line, new_line
        elif marker != "\\":
            change.incomplete = True
            break
        index += 1
    close_run()
    hunk.body = lines[first:index]
    change.hunks.append(hunk)
    probe = index
    while probe < len(lines) and lines[probe].startswith("\\ "):
        probe += 1
    if probe < len(lines):
        extra = lines[probe]
        pair = extra.startswith("--- ") and probe + 1 < len(lines) and lines[probe + 1].startswith("+++ ")
        if not pair and extra.startswith(("+", "-", " ")) and extra.rstrip() != "--":
            change.incomplete = True
    return index


def _apply_extended_header(change: FileChange, line: str) -> None:
    if line.startswith("new file mode "):
        change.added = True
    elif line.startswith("deleted file mode "):
        change.deleted = True
    elif line.startswith("old mode "):
        change.mode_changed = True
    elif line.startswith(("rename from ", "copy from ")):
        change.old_path = _clean_path(line.split(" from ", 1)[1])
    elif line.startswith("rename to "):
        change.new_path = _clean_path(line.removeprefix("rename to "))
        change.renamed = True
    elif line.startswith("copy to "):
        change.new_path = _clean_path(line.removeprefix("copy to "))
        change.copied = True
    elif line == "GIT binary patch" or (line.startswith("Binary files ") and line.endswith(" differ")):
        change.binary = True


def _apply_path_pair(change: FileChange, old: str, new: str) -> None:
    change.paired = True
    change.added = change.added or old == "/dev/null"
    change.deleted = change.deleted or new == "/dev/null"
    if change.old_path is not None and change.new_path is not None:
        return  # The git header or the rename lines already named both sides.
    if old == "/dev/null" or new == "/dev/null":
        path = new if old == "/dev/null" else old
        if path != "/dev/null":
            change.old_path = change.new_path = path[2:] if _PREFIX.match(path) else path
        return
    change.old_path, change.new_path = _strip_prefixes(old, new)


def _git_header_paths(rest: str) -> tuple[str, str] | tuple[None, None]:
    """Both names of a ``diff --git`` header, or None for each when their boundary is unclear."""
    middle = len(rest) // 2
    if rest.startswith('"'):
        match = _QUOTED.match(rest)
        if match is None or not rest[match.end() + 1 :]:
            return None, None
        return _strip_prefixes(_unquote(match[1]), _clean_path(rest[match.end() + 1 :]))
    if rest.endswith('"') and ' "' in rest:
        left, _, quoted = rest.partition(' "')
        return _strip_prefixes(left, _clean_path(f'"{quoted}'))
    if rest[middle : middle + 1] == " ":
        # Unquoted names may contain spaces; equal names always split in the middle.
        old, new = _strip_prefixes(rest[:middle], rest[middle + 1 :])
        if old == new:
            return old, new
    left, separator, right = rest.partition(" b/")
    if left.startswith("a/") and separator and right and " b/" not in right:
        return left[2:], right
    return None, None


def _strip_prefixes(old: str, new: str) -> tuple[str, str]:
    """Drop ``a/`` and ``b/`` style prefixes; equal prefixes are real directories."""
    if old[:2] != new[:2] and _PREFIX.match(old) and _PREFIX.match(new):
        return old[2:], new[2:]
    return old, new


def _clean_path(raw: str) -> str:
    raw = raw.rstrip("\r")
    match = _QUOTED.match(raw)
    return _unquote(match[1]) if match else raw.split("\t", 1)[0]


def _unquote(text: str) -> str:
    def replace(match: re.Match[bytes]) -> bytes:
        code = match[1]
        if code.isdigit() and code[:1] < b"8":
            return bytes([int(code, 8) & 0xFF])
        return _ESCAPED_BYTES.get(code, code)

    return _ESCAPE.sub(replace, text.encode("utf-8", "surrogatepass")).decode("utf-8", "replace")
