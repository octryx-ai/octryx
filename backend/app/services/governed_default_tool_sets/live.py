"""The default tool sets in force: the seed until ``policy_lists.live`` publishes the stored versions."""

from __future__ import annotations

from collections.abc import Mapping

from .model import GovernedToolSet
from .seed import GOVERNED_DEFAULT_TOOL_SETS

_current: Mapping[str, GovernedToolSet] = GOVERNED_DEFAULT_TOOL_SETS


def publish_default_tool_sets(tool_sets: Mapping[str, GovernedToolSet]) -> None:
    # Called by ``policy_lists.live``, which reads the stored versions and is the only writer.
    global _current
    _current = tool_sets


def governed_default_tool_set(capability_type: str | None) -> GovernedToolSet:
    key = str(capability_type or "").strip().lower()
    try:
        return _current[key]
    except KeyError as exc:
        raise ValueError(f"No governed default tool set for capability '{key}'.") from exc


__all__ = ["governed_default_tool_set", "publish_default_tool_sets"]
