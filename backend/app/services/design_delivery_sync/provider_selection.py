"""Which providers a trace sync workflow may use: only installed ones, never a substitute for a missing one."""

from __future__ import annotations

from typing import Any

from .sources import default_providers, delivery_sources

# Set on a workflow whose stored selection includes a provider that is not installed. It is never stored.
NEEDS_CONFIGURATION = "needs_configuration"
UNAVAILABLE = "The trace sync workflow selects a provider that is not installed. Select an installed provider."
NO_PROVIDER = "The trace sync workflow has no installed provider. Install or select one."


def _keys(raw: Any) -> list[str]:
    values = [str(value).strip().lower() for value in raw] if isinstance(raw, list) else []
    return list(dict.fromkeys(value for value in values if value))


def visible_selection(raw: Any) -> dict[str, Any]:
    # The selection as shown: installed providers, and a marker when the stored one needs a decision.
    selected = _keys(raw)
    if not selected:
        return {"providers": default_providers()}
    installed = delivery_sources()
    providers = [key for key in selected if key in installed]
    return {"providers": providers, **({NEEDS_CONFIGURATION: True} if len(providers) < len(selected) else {})}


def saved_selection(item: dict[str, Any], stored: Any) -> list[str]:
    # The selection to store. An untouched one with a missing provider is kept as it was recorded.
    incoming = _keys(item.get("providers"))
    current = visible_selection(stored)
    if current.get(NEEDS_CONFIGURATION):
        untouched = bool(item.get(NEEDS_CONFIGURATION)) and incoming == current["providers"]
        if untouched or not incoming or incoming == _keys(stored):
            return _keys(stored)
    return installed_selection(incoming or None)


def installed_selection(providers: list[str] | None) -> list[str]:
    # The providers to use: the defaults for None, otherwise exactly the named ones or a refusal.
    if providers is None:
        return default_providers()
    selected = _keys(providers)
    if not set(selected) <= delivery_sources().keys():
        raise ValueError(UNAVAILABLE)
    return selected


def require_runnable(workflow: dict[str, Any]) -> None:
    if workflow.get(NEEDS_CONFIGURATION):
        raise ValueError(UNAVAILABLE)
    if not workflow.get("providers"):
        raise ValueError(NO_PROVIDER)
