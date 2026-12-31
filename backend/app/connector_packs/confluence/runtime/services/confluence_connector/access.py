"""Confluence space and page rules shared by tools and publication workflows."""

from typing import Any

from . import rules as page_rules


def normalize_space_rules(config: dict[str, Any]) -> list[dict[str, Any]]:
    rules: list[dict[str, Any]] = []
    for entry in config.get("confluence_allowed_spaces") or []:
        if isinstance(entry, str):
            rules.append({"space_key": entry.strip(), "enabled": True})
            continue
        if isinstance(entry, dict):
            space_key = str(entry.get("space_key") or entry.get("key") or "").strip()
            if space_key:
                rules.append(
                    {
                        "space_key": space_key,
                        "enabled": bool(entry.get("enabled", True)),
                        "label": entry.get("label") or space_key,
                    }
                )
    if not rules:
        default_space_key = str(config.get("confluence_space_key") or "").strip()
        if default_space_key:
            rules.append(
                {
                    "space_key": default_space_key,
                    "enabled": True,
                    "label": default_space_key,
                }
            )
    return rules


def normalize_page_rules(config: dict[str, Any]) -> list[dict[str, Any]]:
    return [rule.public() for rule in page_rules.normalize_page_rules(config.get(page_rules.PAGES_FIELD))]


def space_allowed(config: dict[str, Any], space_key: str) -> bool:
    if not space_key:
        return False
    rules = normalize_space_rules(config)
    if not rules:
        return False
    for entry in rules:
        if entry["space_key"].lower() == space_key.lower():
            return bool(entry.get("enabled", True))
    return False
