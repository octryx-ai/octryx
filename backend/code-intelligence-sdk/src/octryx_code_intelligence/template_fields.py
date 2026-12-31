"""Shared bounded scanner for Helm template actions and their lexical context."""

import re
from collections.abc import Iterator

_STRING = r'"(?:[^"\\\n]|\\.)*+"|`[^`]*+`|' r"'(?:[^'\\\n]|\\.)*+'"
# Both alternatives also match when unterminated, so scanning stays linear.
_ACTION = re.compile(
    rf"""\{{\{{-?\s*/\*(?:.*?\*/|.*)|\{{\{{(?P<body>(?:{_STRING}|[^"'`}}]|\}}(?!\}}))*+)(?P<end>\}}\}})?""", re.DOTALL
)
_KEYWORD = re.compile(r"-?\s*(else\s+with\b|\w+)")
_FIELD = re.compile(
    rf"{_STRING}|(?<![\w.$)\]])(?P<root>\$?)\.(?:(?P<object>Values|Chart)(?P<path>(?:\.\w+)+)"
    r'|Files\.(?:Get|Lines)\s+"(?P<file>[^"\\\n]+)")',
    re.DOTALL,
)
_FRAMES = {"if": "plain", "with": "bound", "range": "bound", "define": "helper", "block": "helper"}


class ScanStopError(Exception):
    pass


def template_fields(text: str, max_depth: int) -> Iterator[tuple[str, tuple[str, ...], int, bool]]:
    """Yield root-context fields as (object, keys, line, inside a named template)."""
    frames: list[str] = []
    line, position = 1, 0
    for action in _ACTION.finditer(text):
        if action["body"] is None:
            continue
        if action["end"] is None:
            raise ScanStopError("malformed template")
        match = _KEYWORD.match(text, *action.span("body"))
        word = " ".join(match[1].split()) if match else ""
        if word == "end":
            del frames[-1:]
            continue
        if word in ("else", "else with") and frames[-1:] == ["bound"]:
            frames[-1] = "plain"  # The alternative branch sees the outer context.
        for field in _FIELD.finditer(text, *action.span("body")):
            # Inside with and range, "." is no longer the root context but "$" still is.
            if (field["object"] or field["file"]) and (field["root"] or "bound" not in frames):
                line += text.count("\n", position, field.start())
                position = field.start()
                if field["file"]:
                    yield "Files", (field["file"],), line, "helper" in frames
                else:
                    yield field["object"], tuple(field["path"][1:].split(".")), line, "helper" in frames
        if word == "else with":
            frames[-1:] = ["bound"]
        elif word in _FRAMES:
            if len(frames) >= max_depth:
                raise ScanStopError("nesting limit reached")
            frames.append(_FRAMES[word])


def chart_files(text: str, max_depth: int) -> Iterator[tuple[str, int]]:
    for name, keys, line, helper in template_fields(text, max_depth):
        if name != "Files" or helper:
            continue
        path = keys[0]
        if "\\" in path or any(part in ("", ".", "..") for part in path.split("/")):
            continue
        if path.startswith(("templates/", "charts/")) or path in ("Chart.yaml", "values.yaml", ".helmignore"):
            continue
        yield path, line
