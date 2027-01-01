"""Offer workflows whose required steps are installed, removing optional steps through their skip exits."""

from __future__ import annotations

import copy
import logging
from typing import Any

from .validation import validate_flow_definition

logger = logging.getLogger(__name__)

_ACTION_NODE, _SUB_WORKFLOW_NODE = "platform_action", "sub_workflow"


def _config(node: dict[str, Any]) -> dict[str, Any]:
    return dict(node.get("config") or {})


def _action_installed(key: str) -> bool:
    from ..workflow_runs.platform.availability import action_available
    from ..workflow_runs.platform.catalog import ACTIONS

    return key in ACTIONS and action_available(key)


def _tool_installed(name: str) -> bool:
    from app.tool_contracts.catalog import BUILT_IN_TOOL_NAMES

    return name in BUILT_IN_TOOL_NAMES


def _step_installed(node: dict[str, Any]) -> bool:
    config = _config(node)
    action, tool = str(config.get("action") or ""), str(config.get("tool") or "")
    return _action_installed(action) if action else not tool or _tool_installed(tool)


def _without_optional_step(definition: dict[str, Any], node_id: str) -> bool:
    # Route around the step through its ``skipped`` exit; ``False`` when it ships none.
    from ..workflow_runs.platform.catalog import SKIPPED

    edges = definition.get("edges") or []
    target = next((edge["target_node_id"] for edge in edges
                   if edge.get("source_node_id") == node_id and edge.get("when") == SKIPPED), None)
    if target is None:
        return False
    definition["nodes"] = [node for node in definition["nodes"] if node.get("id") != node_id]
    definition["edges"] = [{**edge, "target_node_id": target} if edge.get("target_node_id") == node_id else edge
                           for edge in edges if edge.get("source_node_id") != node_id]
    return True


def _narrow_tools(node: dict[str, Any]) -> list[str]:
    # Drop absent tools from a phase. An allowlist is never emptied: that would read as "no restriction".
    config = node.get("config") or {}
    policy = config.get("tool_policy") or {}
    missing = []
    for name in ("allowlist", "denylist"):
        tools = policy.get(name) or []
        kept = [tool for tool in tools if _tool_installed(tool)]
        if name == "allowlist" and tools and not kept:
            missing.append(f"tools of {node.get('id')}")
        elif len(kept) != len(tools):
            policy[name] = kept
    for check in (config.get("workflow_contract") or {}).get("checks") or []:
        tools = (check.get("params") or {}).get("tools") or []
        required = check.get("type") == "tool_called" and check.get("blocking")
        if required and tools and not any(_tool_installed(tool) for tool in tools):
            missing.append(f"checked tool {', '.join(tools)}")
    return missing


def fit_definition(definition: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    # The definition as this installation can run it, and what it still misses.
    fitted = copy.deepcopy(definition)
    missing: list[str] = []
    for node in list(fitted.get("nodes") or []):
        if node.get("type") == _ACTION_NODE and not _step_installed(node):
            if not _without_optional_step(fitted, str(node.get("id"))):
                config = _config(node)
                missing.append(str(config.get("action") or config.get("tool")))
            continue
        missing += _narrow_tools(node)
    return fitted, missing


def _follow_ups(definition: dict[str, Any]) -> set[str]:
    keys = set()
    for node in definition.get("nodes") or []:
        config = _config(node)
        if node.get("type") == _SUB_WORKFLOW_NODE:
            keys.add(str(config.get("workflow_key") or ""))
        keys.add(str(dict(config.get("params") or {}).get("story_workflow") or ""))
    return keys - {""}


def _fitted_seed(seed: dict[str, Any]) -> dict[str, Any] | None:
    fitted, missing = fit_definition(seed["definition"])
    if not missing and fitted == seed["definition"]:
        return seed
    if not missing and "definition_source" in seed:
        missing = ["a step of its pinned composition"]  # a compiled composite is stored exactly as composed
    if not missing and not validate_flow_definition(fitted)["valid"]:
        missing = ["a valid graph without its optional steps"]
    if missing:
        logger.info("Shipped workflow not offered: key=%s missing=%s", seed["key"], "; ".join(missing))
        return None
    return {**seed, "definition": fitted, "fitted": True}


def installed_seeds(seeds: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    # The seeds this installation can run, by key. A seed whose follow-up workflow is withheld is withheld too.
    shipped = {seed["key"] for seed in seeds}
    offered = {seed["key"]: fitted for seed in seeds if (fitted := _fitted_seed(seed)) is not None}
    while broken := [key for key, seed in offered.items()
                     if (_follow_ups(seed["definition"]) & shipped) - offered.keys()]:
        for key in broken:
            logger.info("Shipped workflow not offered: key=%s missing=its follow-up workflow", key)
            del offered[key]
    return offered


__all__ = ["fit_definition", "installed_seeds"]
