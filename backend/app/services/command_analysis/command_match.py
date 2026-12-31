"""Parsed commands (``command_analysis.command_parser``) matched against the prefixes of the gateway tool policy."""

from __future__ import annotations

import posixpath
from collections.abc import Sequence

from .command_tokens import Segment

# git's global options before its subcommand (``git -C . -c k=v push``): the subcommand decides, not its position.
_GIT_OPTIONS_WITH_VALUE = frozenset({"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path",
                                     "--super-prefix", "--config-env", "--attr-source"})


def git_normalized(segment: Segment) -> Segment:
    if not segment or posixpath.basename(segment[0]) != "git":
        return segment
    index = 1
    while index < len(segment) and segment[index].startswith("-"):
        index += 2 if segment[index] in _GIT_OPTIONS_WITH_VALUE else 1
    return (segment[0], *segment[index:])


def segment_matches(segment: Segment, prefix: Sequence[str]) -> bool:
    segment = git_normalized(segment) if prefix and prefix[0] == "git" else segment
    if not prefix or len(segment) < len(prefix):
        return False
    if posixpath.basename(segment[0]) != prefix[0]:
        return False
    return tuple(segment[1 : len(prefix)]) == tuple(prefix[1:])


def segment_has_argument(segment: Segment, argument: str) -> bool:
    return any(token == argument or token.startswith(f"{argument}=") for token in segment[1:])


def first_matching_segment(segments: Sequence[Segment], prefix: Sequence[str]) -> Segment | None:
    return next((segment for segment in segments if segment_matches(segment, prefix)), None)


__all__ = ["first_matching_segment", "git_normalized", "segment_has_argument", "segment_matches"]
