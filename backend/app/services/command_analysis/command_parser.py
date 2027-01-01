"""The commands a shell line runs, nested ones included, and the files it redirects to: a guardrail, not a sandbox."""

from __future__ import annotations

import posixpath

from .command_tokens import (
    MAX_COMMAND_CHARS,
    MAX_NESTING,
    MAX_SEGMENTS,
    REDIRECT_CHARS,
    SEPARATOR_CHARS,
    SHELLS,
    WRAPPERS,
    Segment,
    is_env_assignment,
    is_operator,
    strip_heredoc_bodies,
    tokenize,
    without_data_heredocs,
)


def _normalize(words: list[str]) -> Segment:
    index = 0
    while index < len(words):
        if is_env_assignment(words[index]):
            index += 1
        elif words[index] in WRAPPERS:
            index += 1
        else:
            break
    return tuple(words[index:])


def _split(tokens: list[str]) -> list[list[str]]:
    segments: list[list[str]] = [[]]
    skip_target = False
    for token in tokens:
        if is_operator(token):
            if any(char in SEPARATOR_CHARS for char in token) or not any(char in REDIRECT_CHARS for char in token):
                segments.append([])
                skip_target = False
            else:
                skip_target = True
            continue
        if skip_target:
            skip_target = False
            continue
        segments[-1].append(token)
    return [segment for segment in segments if segment]


def _substitutions(word: str) -> list[str]:
    inner: list[str] = []
    start = word.find("$(")
    if start >= 0:
        end = word.rfind(")")
        if end > start:
            inner.append(word[start + 2 : end])
    parts = word.split("`")
    inner.extend(parts[1:-1:2])
    return inner


def _nested(segment: Segment) -> list[str]:
    nested: list[str] = []
    if not segment:
        return nested
    name = posixpath.basename(segment[0])
    if name in SHELLS and "-c" in segment[1:]:
        position = segment.index("-c", 1)
        if position + 1 < len(segment):
            nested.append(segment[position + 1])
    elif name == "eval" and len(segment) > 1:
        nested.append(" ".join(segment[1:]))
    for word in segment[1:]:
        if "$(" in word or "`" in word:
            nested.extend(_substitutions(word))
    return nested


def _parse(command: str, depth: int) -> list[Segment] | None:
    text = without_data_heredocs(command.replace("\\\n", " "))
    try:
        tokens = tokenize(text)
    except ValueError:
        try:
            tokens = tokenize(strip_heredoc_bodies(text))
        except ValueError:
            return None
    segments = [segment for segment in (_normalize(words) for words in _split(tokens)) if segment]
    result: list[Segment] = list(segments)
    if depth < MAX_NESTING:
        for segment in segments:
            for inner in _nested(segment):
                parsed = _parse(inner, depth + 1)
                if parsed is None:
                    return None
                result.extend(parsed)
    return result


def _parse_raw(command: str, depth: int) -> list[Segment] | None:
    text = without_data_heredocs(command.replace("\\\n", " "))
    try:
        tokens = tokenize(text)
    except ValueError:
        try:
            tokens = tokenize(strip_heredoc_bodies(text))
        except ValueError:
            return None
    segments = [tuple(words) for words in _split(tokens) if words]
    result: list[Segment] = list(segments)
    if depth < MAX_NESTING:
        for segment in segments:
            # The nested commands of the normalized form; a wrapper or assignment before them stays visible.
            for inner in _nested(_normalize(list(segment))):
                parsed = _parse_raw(inner, depth + 1)
                if parsed is None:
                    return None
                result.extend(parsed)
    return result


def raw_command_segments(command: str) -> list[Segment] | None:
    text = str(command or "")
    if len(without_data_heredocs(text)) > MAX_COMMAND_CHARS:  # a file's content written by a heredoc is no command
        return None
    # Wrappers and assignments stay: a read-only decision must see ``env PATH=/x kubectl``.
    segments = _parse_raw(text, 0)
    if segments is None or len(segments) > MAX_SEGMENTS:
        return None
    return segments


def command_segments(command: str) -> list[Segment] | None:
    text = str(command or "")
    if len(without_data_heredocs(text)) > MAX_COMMAND_CHARS:  # a file's content written by a heredoc is no command
        return None
    segments = _parse(text, 0)
    if segments is None or len(segments) > MAX_SEGMENTS:
        return None
    return segments


def _redirection_words(command: str) -> list[str] | None:
    text = strip_heredoc_bodies(str(command or ""))
    try:
        tokens = tokenize(text)
    except ValueError:
        return None
    words: list[str] = []
    for index, token in enumerate(tokens):
        if not is_operator(token) or ">" not in token:
            continue
        following = tokens[index + 1] if index + 1 < len(tokens) else ""
        # ``2>&1`` and ``>&2`` duplicate a descriptor and write no file.
        if following.startswith("&") or (token.endswith("&") and following.isdigit()):
            continue
        words.append(following)
    return words


def writes_by_redirection(command: str) -> bool | None:
    words = _redirection_words(command)
    return None if words is None else bool(words)


def redirection_targets(command: str) -> list[str] | None:
    # None: the command does not parse. A redirection without a word after it names no file.
    words = _redirection_words(command)
    return None if words is None else [word for word in words if word]


__all__ = ["command_segments", "raw_command_segments", "redirection_targets", "writes_by_redirection"]
