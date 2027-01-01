"""Where an install came from."""

from __future__ import annotations

from ...models.runtime.plugin_install import PluginInstall

SOURCE_KIND = "image"


def from_image(row: PluginInstall) -> bool:
    return (row.source_json or {}).get("kind") == SOURCE_KIND


__all__ = ["SOURCE_KIND", "from_image"]
