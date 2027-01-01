"""Command line options of ``octryx-impact`` and their valid combinations."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence


def _bounded(low: int, high: int) -> Callable[[str], int]:
    def parse(text: str) -> int:
        try:
            value = int(text)
        except ValueError:
            value = low - 1
        if not low <= value <= high:
            raise argparse.ArgumentTypeError(f"expected an integer from {low} to {high}")
        return value

    return parse


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="octryx-impact",
        description="Report the code affected by a symbol, a file or a change, as JSON.",
        epilog="Exit status: 0 for a result (ready, partial, truncated), 1 when no node was selected, 2 on error.",
        allow_abbrev=False,
    )
    parser.add_argument("--format", choices=("text", "json"), default="json", help="compact terminal view or full JSON")
    parser.add_argument(
        "--history", action="store_true", help="show local commit and ticket leads for up to three starting nodes"
    )
    parser.add_argument("--repo", metavar="PATH", help="trusted local git repository; only commits are read")
    parser.add_argument("--revision", metavar="REV", help="revision to index, the base of --compare (default: HEAD)")
    parser.add_argument(
        "--side", choices=("base", "head"), default="base", help="revision to analyze when comparing commits"
    )
    parser.add_argument("--snapshot", metavar="JSON", help="use an exported snapshot instead of indexing --repo")
    query = parser.add_mutually_exclusive_group()
    query.add_argument("--compare", metavar="REV", help="head side: impact of the change from --revision to REV")
    query.add_argument("--symbol", metavar="NAME", help="impact of a symbol")
    query.add_argument("--node-id", metavar="ID", help="impact of an exact graph node")
    parser.add_argument("--path", metavar="FILE", help="impact of a repository-relative file, or the file of --symbol")
    parser.add_argument("--include", metavar="GLOB", action="append", default=[],
                        help="index exactly the matching paths instead of the default source and configuration "
                             "types; repeatable; '*' also matches '/'")  # fmt: skip
    parser.add_argument("--export", metavar="FILE", help="write the snapshot to a new file")
    parser.add_argument("--depth", type=_bounded(1, 32), default=3, help="1 to 32 (default: 3)")
    parser.add_argument("--max-nodes", type=_bounded(1, 10_000), default=100, help="1 to 10000 (default: 100)")
    args = parser.parse_args(argv)

    if args.history and not (args.repo and (args.symbol or args.node_id or args.path or args.compare)):
        parser.error("--history requires a repository and a selected node or comparison")
    if args.side == "head" and args.compare is None:
        parser.error("--side head requires --compare")
    if args.repo is None and args.snapshot is None:
        parser.error("--repo or --snapshot is required")
    if "" in (args.symbol, args.path, args.node_id):
        parser.error("--symbol, --path and --node-id must not be empty")
    if args.path is not None and (args.compare is not None or args.node_id is not None):
        parser.error("--path combines only with --symbol")
    if args.repo is None and (args.compare is not None or args.revision is not None):
        parser.error("--compare and --revision require --repo")
    if args.snapshot is not None and args.repo is not None and args.compare is None:
        parser.error("--snapshot takes --repo only together with --compare")
    if args.snapshot is not None and (args.include or args.export is not None):
        parser.error("--include and --export require indexing --repo, not --snapshot")
    if args.compare is args.symbol is args.path is args.node_id is args.export is None:
        parser.error("one of --compare, --symbol, --path, --node-id or --export is required")
    return args
