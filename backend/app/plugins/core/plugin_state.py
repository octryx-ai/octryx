"""The stored on/off choice per plugin id; a plugin without an entry is on."""

import json
import logging
from pathlib import Path

from app.services.error_facts import error_text

log = logging.getLogger(__name__)


def read_plugin_state(path: Path) -> dict[str, bool]:
    if path.exists():
        try:
            return json.loads(path.read_text())
        except (OSError, ValueError) as e:
            log.warning("Failed to load plugin state: %s", error_text("plugin_state_load_failed", e))
    return {}


def write_plugin_state(path: Path, state: dict[str, bool]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state, indent=2))
    except (OSError, TypeError, ValueError) as e:
        log.error("Failed to save plugin state: %s", error_text("plugin_state_save_failed", e))


__all__ = ["read_plugin_state", "write_plugin_state"]
