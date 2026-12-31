"""Read `git diff` output strictly: whatever Git would not write is an error, never a guess."""

import re

__all__ = ["added_lines"]

_HUNK = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: .*)?", re.ASCII)
_HEADER = re.compile(
    r"((?:old|new|deleted file|new file) mode|(?:copy|rename) (?:from|to)|(?:dis)?similarity index|index) (.+)"
)
_EMPTY_BLOB = re.compile(r"(?:0+\.\.)?(?:e69de29|473a0f4)[0-9a-f]*(?:\.\.0+)?")
_QUOTED = re.compile(r'"((?:[^"\\]|\\(?:[0-3][0-7]{2}|[abtnvfr"\\]))*)"')
_NO_NEWLINE = "\\ No newline at end of file"


def added_lines(diff: str) -> dict[str, dict[int, str]]:
    """Map each file in the target revision to its added lines by line number.

    Deleted files are left out; files changed without added lines map to an empty dict.
    Raises ValueError when the patch is malformed, visibly cut off, binary, or a combined diff.
    """
    if not diff:
        return {}
    if not diff.endswith("\n"):
        raise ValueError("patch does not end with a newline")
    lines = diff[:-1].split("\n")
    files: dict[str, dict[int, str]] = {}
    position = 0
    while position < len(lines):
        path, added, position = _read_file(lines, position)
        if path in files:
            raise ValueError(f"patch changes {path!r} more than once")
        if path is not None:
            files[path] = added
    return files


def _read_file(lines: list[str], position: int) -> tuple[str | None, dict[int, str], int]:
    title = lines[position]
    if not title.startswith("diff --git "):
        raise ValueError(f"expected a file header at patch line {position + 1}")
    position += 1
    headers: dict[str, str] = {}
    while position < len(lines) and (match := _HEADER.fullmatch(lines[position])):
        if match[1] in headers:
            raise ValueError(f"repeated header at patch line {position + 1}")
        headers[match[1]] = match[2]
        position += 1
    old, new = _file_names(title.removeprefix("diff --git "), headers)
    path = _decode_path(new, "b/")
    created, deleted = "new file mode" in headers, "deleted file mode" in headers
    added: dict[int, str] = {}
    if position < len(lines) and lines[position].startswith("--- "):
        names = [line.removesuffix("\t") for line in lines[position : position + 2]]
        if names != ["--- /dev/null" if created else f"--- {old}", "+++ /dev/null" if deleted else f"+++ {new}"]:
            raise ValueError(f"inconsistent file names at patch line {position + 1}")
        added, position = _read_hunks(lines, position + 2, created, deleted)
    elif not _complete_without_hunks(headers):
        raise ValueError(f"no readable content change for {path!r}")
    return None if deleted else path, added, position


def _file_names(title: str, headers: dict[str, str]) -> tuple[str, str]:
    """Return the raw old and new names, which the title line must confirm."""
    kind = "copy" if "copy to" in headers else "rename"
    if f"{kind} to" in headers:
        old = _with_prefix(headers.get(f"{kind} from", ""), "a/")
        new = _with_prefix(headers[f"{kind} to"], "b/")
        _decode_path(old, "a/")
    else:
        middle = len(title) // 2
        old, new = title[:middle], title[middle + 1 :]
        if _decode_path(old, "a/") != _decode_path(new, "b/"):
            raise ValueError("file header names two different files")
    if title != f"{old} {new}":
        raise ValueError("file header contradicts its file names")
    return old, new


def _with_prefix(name: str, prefix: str) -> str:
    return f'"{prefix}{name[1:]}' if name.startswith('"') else prefix + name


def _decode_path(name: str, prefix: str) -> str:
    """Undo Git's C-style quoting and accept only plain repository-relative paths."""
    if name.startswith('"'):
        if not (quoted := _QUOTED.fullmatch(name)):
            raise ValueError("invalid quoted path")
        # The escapes encode UTF-8 bytes, which unicode_escape yields as Latin-1 characters.
        name = quoted[1].encode().decode("unicode_escape").encode("latin-1").decode()
    path = name.removeprefix(prefix)
    unsafe_part = any(part in ("", ".", "..") or part.lower() == ".git" for part in path.split("/"))
    if path == name or unsafe_part or re.search(r"[\x00-\x1f\x7f\\]|^[A-Za-z]:", path):
        raise ValueError(f"path is not allowed: {name!r}")
    return path


def _complete_without_hunks(headers: dict[str, str]) -> bool:
    """Tell a real change without content from a patch whose content is missing."""
    if "new file mode" in headers or "deleted file mode" in headers:
        return _EMPTY_BLOB.fullmatch(headers.get("index", "")) is not None
    if "index" in headers:
        return False
    if "rename to" in headers or "copy to" in headers:
        return headers.get("similarity index") == "100%"
    return "old mode" in headers and "new mode" in headers


def _read_hunks(lines: list[str], position: int, created: bool, deleted: bool) -> tuple[dict[int, str], int]:
    added: dict[int, str] = {}
    old_end = new_end = 1
    first = position
    file_ended = False
    while position < len(lines) and (match := _HUNK.fullmatch(lines[position])):
        if file_ended:
            raise ValueError(f"hunk after the end of the file at patch line {position + 1}")
        old_count, new_count = int(match[2] or 1), int(match[4] or 1)
        # For an empty side Git names the line before the change.
        old_start = int(match[1]) + (old_count == 0)
        new_start = int(match[3]) + (new_count == 0)
        # Unchanged lines between hunks move both sides equally; a gap means a hunk is missing.
        if old_start < old_end or old_start - old_end != new_start - new_end:
            raise ValueError(f"inconsistent hunk position at patch line {position + 1}")
        if (created and old_count) or (deleted and new_count) or not (old_count or new_count):
            raise ValueError(f"hunk contradicts its file at patch line {position + 1}")
        old_end, new_end = old_start + old_count, new_start + new_count
        position, file_ended = _read_hunk(lines, position + 1, (old_count, new_start, new_end), added)
    if position == first:
        raise ValueError(f"expected a hunk at patch line {position + 1}")
    return added, position


def _read_hunk(
    lines: list[str], position: int, span: tuple[int, int, int], added: dict[int, str]
) -> tuple[int, bool]:
    """Collect one hunk's added lines and tell whether it reaches the end of the file.

    `span` is the old line count, the new start, and the new end.
    """
    old_left, number, new_end = span
    file_ended = False
    while old_left or number < new_end:
        # Git writes blank context lines without the space under diff.suppressBlankEmpty.
        kind = (lines[position][:1] or " ") if position < len(lines) else ""
        if kind not in ("+", "-", " "):
            raise ValueError(f"incomplete hunk at patch line {position + 1}")
        if kind == "+":
            added[number] = lines[position][1:]
        old_left -= kind != "+"
        number += kind != "-"
        if old_left < 0 or number > new_end:
            raise ValueError(f"hunk exceeds its line count at patch line {position + 1}")
        position += 1
        if position < len(lines) and lines[position] == _NO_NEWLINE:
            # Only the last line of a side can lack its newline; a context line ends both sides.
            if (kind != "+" and old_left) or (kind != "-" and number < new_end):
                raise ValueError(f"misplaced end of file at patch line {position + 1}")
            file_ended = True
            position += 1
    return position, file_ended
