"""The one decision on read-only kubectl commands, for the Kubernetes tools and every command analyzer."""

from __future__ import annotations

from collections.abc import Sequence

from .kubectl_args import CONNECTION_OVERRIDE_FLAGS, parse_kubectl_args

# Output formats that print the API answer or apply an INLINE template. The ``*-file`` formats
# (``go-template-file``, ``jsonpath-file``, ``custom-columns-file``, ``templatefile``) read a local file
# named by the agent, and so does ``--template`` with them: refused. Anything else fails closed.
INLINE_OUTPUT_FORMATS: frozenset[str] = frozenset({
    "json", "yaml", "wide", "name", "jsonpath", "jsonpath-as-json", "go-template", "template", "custom-columns",
    "plaintext", "plaintext-openapiv2",
})
# Read leaves where a positional word would be a further subcommand (``cluster-info dump`` writes files).
_BARE_LEAVES = frozenset({"cluster-info"})


def kubectl_is_read_only(args: Sequence[str], *, context_selectable: bool = False) -> bool:
    if not args:
        return False
    parsed = parse_kubectl_args(args)
    if parsed is None or parsed.leaf is None:
        return False
    overrides = set(parsed.flags) & CONNECTION_OVERRIDE_FLAGS
    if context_selectable:
        overrides.discard("context")
    if overrides:
        return False
    if any(name == "output" and not _inline_output(value) for name, value in parsed.values):
        return False
    return not (parsed.leaf in _BARE_LEAVES and parsed.positionals)


def _inline_output(value: str) -> bool:
    return value.split("=", 1)[0] in INLINE_OUTPUT_FORMATS


def kubectl_subcommand(args: Sequence[str]) -> str:
    parsed = parse_kubectl_args(args)
    return parsed.path[0] if parsed is not None and parsed.path else ""


__all__ = ["INLINE_OUTPUT_FORMATS", "kubectl_is_read_only", "kubectl_subcommand"]
