"""The patterns of a structured profile, run on a capped text with the interface of Python's ``re``."""

from __future__ import annotations

from collections.abc import Callable, Iterator

from ...safe_patterns import compile_checked

MAX_MATCH_INPUT_CHARS = 200_000


def _capped(text: str) -> str:
    return text if len(text) <= MAX_MATCH_INPUT_CHARS else text[:MAX_MATCH_INPUT_CHARS]


class ProfileMatch:
    __slots__ = ("_match", "_names")

    def __init__(self, match, names: dict[str, int]) -> None:
        self._match = match
        self._names = names

    def _index(self, group: int | str) -> int:
        if isinstance(group, str):
            if group not in self._names:
                raise IndexError("no such group")
            return self._names[group]
        return group

    def group(self, *groups: int | str):
        return self._match.group(*(self._index(group) for group in groups)) if groups else self._match.group()

    def __getitem__(self, group: int | str):
        return self._match.group(self._index(group))

    def groups(self, default=None) -> tuple:
        return self._match.groups(default)

    def groupdict(self, default=None) -> dict:
        return self._match.groupdict(default)

    def start(self, group: int | str = 0) -> int:
        return self._match.start(self._index(group))

    def end(self, group: int | str = 0) -> int:
        return self._match.end(self._index(group))

    def span(self, group: int | str = 0) -> tuple[int, int]:
        return self._match.span(self._index(group))


class ProfilePattern:
    __slots__ = ("pattern", "groupindex", "_regexp")

    def __init__(self, pattern: str, regexp) -> None:
        self.pattern = pattern
        self._regexp = regexp
        self.groupindex: dict[str, int] = dict(regexp.groupindex)

    def __repr__(self) -> str:
        return f"ProfilePattern({self.pattern!r})"

    def _wrap(self, match) -> ProfileMatch | None:
        return None if match is None else ProfileMatch(match, self.groupindex)

    def search(self, text: str) -> ProfileMatch | None:
        return self._wrap(self._regexp.search(_capped(text)))

    def match(self, text: str) -> ProfileMatch | None:
        return self._wrap(self._regexp.match(_capped(text)))

    def fullmatch(self, text: str) -> ProfileMatch | None:
        if len(text) > MAX_MATCH_INPUT_CHARS:
            return None
        return self._wrap(self._regexp.fullmatch(text))

    def finditer(self, text: str) -> Iterator[ProfileMatch]:
        for match in self._regexp.finditer(_capped(text)):
            yield ProfileMatch(match, self.groupindex)

    def sub(self, repl: Callable[[ProfileMatch], str], text: str) -> str:
        head = self._regexp.sub(lambda match: repl(ProfileMatch(match, self.groupindex)), _capped(text))
        return head + text[MAX_MATCH_INPUT_CHARS:]


def check_pattern(pattern: str) -> ProfilePattern:
    return ProfilePattern(pattern, compile_checked(pattern))


__all__ = [
    "MAX_MATCH_INPUT_CHARS",
    "ProfileMatch",
    "ProfilePattern",
    "check_pattern",
]
