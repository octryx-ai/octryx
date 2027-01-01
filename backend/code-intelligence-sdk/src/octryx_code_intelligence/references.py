"""File mentions in scripts, Markdown and .gitattributes. Nothing is executed.

A mention is only a candidate value with its line. The caller resolves it against supplied paths.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from urllib.parse import unquote

from .static_paths import HERE as _HERE
from .static_paths import shell_bindings, substitute

SHELL_SUFFIXES = frozenset("sh bash zsh ksh".split())
POWERSHELL_SUFFIXES = frozenset("ps1 psm1".split())
BATCH_SUFFIXES = frozenset("bat cmd".split())
MARKDOWN_SUFFIXES = frozenset("md markdown".split())
MENTION_SUFFIXES = SHELL_SUFFIXES | POWERSHELL_SUFFIXES | BATCH_SUFFIXES | MARKDOWN_SUFFIXES


@dataclass(frozen=True, slots=True)
class Mention:
    value: str
    line: int
    relation: str = "references"
    # False when the working directory, which is unknown, decides what the value means.
    anchored: bool = False
    # None is the directory of the containing file; "" is the repository root.
    base: str | None = None
    inferred: bool = False


_SELF = r'"?(?:\$0|\$\{0\}|\$BASH_SOURCE|\$\{BASH_SOURCE(?:\[0\])?\})"?'
_DIRNAME = re.compile(
    rf"\$\([ \t]*dirname[ \t]+(?:--[ \t]+)?{_SELF}[ \t]*\)"
    rf"|`dirname[ \t]+(?:--[ \t]+)?{_SELF}[ \t]*`"
    r"|\$\{(?:BASH_SOURCE(?:\[0\])?|0)%/\*\}"
)
_PHYSICAL = re.compile(
    rf'\$\([ \t]*cd[ \t]+(?:-P[ \t]+)?(?:--[ \t]+)?"?{_HERE}(?P<up>(?:/\.\.)*)/?"?[ \t]*'
    r"(?:>[ \t]*/dev/null(?:[ \t]+2>&1)?[ \t]*)?&&[ \t]*pwd(?:[ \t]+-P)?[ \t]*\)"
)
_SHELL_TOKEN = re.compile(
    r"""
    (?P<space>[ \t\r\f\v]+|\\\r?\n|\#[^\n]*)
    |(?P<newline>\n)
    |(?P<heredoc><<-?[ \t]*(?P<mark>["']?)(?P<tag>[A-Za-z_]\w*)(?P=mark))
    |(?P<operator>[;&|()<>`]+)
    |(?P<word>(?:"(?:[^"\\]|\\.)*+"?|'[^']*+'?|\\[^\n]|[^\s;&|()<>`"'\\])++)
    |(?P<other>.)
    """,
    re.VERBOSE | re.DOTALL,
)
_SHELL_ASSIGNMENT = re.compile(r"[A-Za-z_]\w*\+?=")
_SHELL_PREFIXES = frozenset(
    "if then else elif while until do ! { } time exec sudo command env nohup export readonly local declare".split()
)
_SHELL_TEXT_COMMANDS = frozenset(("echo", "printf"))

_POWERSHELL_COMMENT = re.compile(r"<#(?:.*?#>|.*)", re.DOTALL)
_POWERSHELL_LINE = re.compile(
    r"""[ \t]*(?P<verb>\.|&|Import-Module(?:[ \t]+-Name)?|using[ \t]+module)[ \t]+"""
    r"""(?:"(?P<double>[^"\n]+)"|'(?P<single>[^'\n]+)'|(?P<plain>[^\s"';|#()]+))""",
    re.IGNORECASE,
)
_POWERSHELL_HERE = re.compile(r"\$(?:PSScriptRoot|\{PSScriptRoot\})[\\/]+", re.IGNORECASE)
_BATCH_LINE = re.compile(r'[ \t]*@?[ \t]*call[ \t]+(?:"(?P<quoted>[^"\n]+)"|(?P<plain>[^\s"&|<>]+))', re.IGNORECASE)
_BATCH_HERE = re.compile(r"%~dp0[\\/]*", re.IGNORECASE)

_MARKDOWN_COMMENT = re.compile(r"<!--(?:.*?-->|.*)", re.DOTALL)
_MARKDOWN_FENCE = re.compile(r" {0,3}(?P<fence>`{3,}|~{3,})(?P<rest>.*)")
_MARKDOWN_CODE = re.compile(r"`+[^`]*`+")
_MARKDOWN_LINK = re.compile(
    r"\]\([ \t]*(?:<(?P<angle>[^<>]*)>|(?P<plain>[^\s()<>]+(?:\([^\s()]*\)[^\s()<>]*)*))"
    r"|^ {0,3}\[(?!\^)[^\]]+\]:[ \t]*<?(?P<definition>[^\s<>]+)"
)


def mentions(name: str, suffix: str, text: str) -> Iterator[Mention]:
    if name == ".gitattributes":
        for pattern, line in attribute_rules(text):
            if not re.search(r"[*?\[\\]", pattern):
                yield Mention(pattern.lstrip("/"), line, anchored=True)
    elif suffix in SHELL_SUFFIXES:
        yield from _shell(text)
    elif suffix in POWERSHELL_SUFFIXES:
        yield from _powershell(text)
    elif suffix in BATCH_SUFFIXES:
        yield from _batch(text)
    elif suffix in MARKDOWN_SUFFIXES:
        yield from _markdown(text)


def attribute_rules(text: str) -> Iterator[tuple[str, int]]:
    """Return path patterns that carry at least one attribute; macro definitions are not paths."""
    for number, raw in enumerate(text.split("\n"), 1):
        content = raw.strip()
        if not content or content.startswith(("#", "[attr]")):
            continue
        if content.startswith('"'):
            pattern, closed, attributes = content[1:].partition('"')
            if not closed or "\\" in pattern:
                continue
        else:
            pattern, *rest = content.split(None, 1)
            attributes = rest[0] if rest else ""
        if pattern and attributes.strip():
            yield pattern, number


def _blank(match: re.Match[str]) -> str:
    return "\n" * match[0].count("\n")


def _shell(text: str) -> Iterator[Mention]:
    text = _DIRNAME.sub(_HERE, text.replace(_HERE, " "))
    text = _PHYSICAL.sub(lambda match: _HERE + match["up"], text)
    known, until = shell_bindings(text)
    line, position = 1, 0
    command, redirect, verb = True, False, ""
    heredocs: list[str] = []
    while match := _SHELL_TOKEN.match(text, position):
        token, number = match[0], line
        bindings = known if number <= until else {}
        line += token.count("\n")
        position = match.end()
        if match["heredoc"]:
            heredocs.append(match["tag"])
        elif match["newline"]:
            command, redirect, verb = True, False, ""
            for tag in heredocs:
                end = re.compile(rf"^\t*{tag}\r?$", re.MULTILINE).search(text, position)
                if end is None:
                    return
                line += text.count("\n", position, end.end())
                position = end.end()
            heredocs.clear()
        elif match["operator"]:
            if ">" in token and token[-1] not in "()":
                redirect = True
            elif token.strip("<"):
                command, redirect, verb = True, False, ""
        elif not match["word"]:
            continue
        elif redirect:
            redirect = False
        elif command:
            if token in _SHELL_PREFIXES:
                continue
            if assignment := _SHELL_ASSIGNMENT.match(token):
                mention = _shell_word(token[assignment.end() :], number, {})
            else:
                command, verb = False, token
                mention = _shell_word(token, number, bindings) if "/" in token or "$" in token else None
            if mention:
                yield mention
        elif verb in (".", "source"):
            verb = "arguments"
            if mention := _shell_word(token, number, bindings, "includes"):
                yield mention
        elif verb not in _SHELL_TEXT_COMMANDS:
            value = token.partition("=")[2] if token.startswith("-") else token
            if mention := _shell_word(value, number, bindings):
                yield mention


def _shell_word(word: str, line: int, bindings: dict[str, str], relation: str = "references") -> Mention | None:
    if "\\" in word or ("'" in word and _HERE in word):
        return None
    value = word.replace('"', "").replace("'", "")
    inferred = "$" in value
    if inferred:
        if "'" in word or not (value := substitute(value, bindings)):
            return None
    anchored = value.startswith(f"{_HERE}/")
    if anchored:
        value = value[1:].lstrip("/")
    if not value or _HERE in value or not (anchored or "/" in value or "." in value):
        return None
    return Mention(value, line, relation, anchored, inferred=inferred)


def _powershell(text: str) -> Iterator[Mention]:
    for number, line in enumerate(_POWERSHELL_COMMENT.sub(_blank, text).split("\n"), 1):
        if match := _POWERSHELL_LINE.match(line):
            value = match["double"] or match["single"] or match["plain"]
            here = _POWERSHELL_HERE.match(value) if not match["single"] else None
            value = value[here.end() :] if here else value
            # A bare module name is looked up in the module path, not beside the script.
            if here or "/" in value or "\\" in value:
                yield Mention(value, number, "references" if match["verb"] == "&" else "includes", bool(here))


def _batch(text: str) -> Iterator[Mention]:
    for number, line in enumerate(text.split("\n"), 1):
        if match := _BATCH_LINE.match(line):
            value = match["quoted"] or match["plain"]
            here = _BATCH_HERE.match(value)
            yield Mention(value[here.end() :] if here else value, number, anchored=bool(here))


def _markdown(text: str) -> Iterator[Mention]:
    fence = ""
    for number, line in enumerate(_MARKDOWN_COMMENT.sub(_blank, text).split("\n"), 1):
        marker = _MARKDOWN_FENCE.match(line)
        if fence:
            if marker and marker["fence"].startswith(fence) and not marker["rest"].strip():
                fence = ""
            continue
        if marker:
            fence = marker["fence"]
            continue
        for match in _MARKDOWN_LINK.finditer(_MARKDOWN_CODE.sub(" ", line)):
            target = match["angle"] or match["plain"] or match["definition"] or ""
            value = unquote(target.partition("#")[0].partition("?")[0])
            rooted = value.startswith("/") and not value.startswith("//")
            if value:
                yield Mention(value[1:] if rooted else value, number, anchored=True, base="" if rooted else None)


__all__ = ["MENTION_SUFFIXES", "Mention", "attribute_rules", "mentions"]
