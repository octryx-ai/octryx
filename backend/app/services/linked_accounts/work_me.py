"""The person's own "you" choice for "My work", supplied by the installed tracker pack that has one."""

from __future__ import annotations

from types import ModuleType

from app.connector_registry import provider_modules


def tracker_choice() -> ModuleType | None:
    # The pack module with ``SOURCE_TYPE``, ``read_me``, ``choose_me`` and ``clear_me``; ``None``: none installed.
    offered = provider_modules("work_me", point="work.personal")
    if len(offered) > 1:
        raise ValueError(f"Several installed packs own the My work choice: {', '.join(offered)}")
    return next(iter(offered.values()), None)


__all__ = ["tracker_choice"]
