"""Local stop requests and verification results shared by the command-line drivers."""

from __future__ import annotations

import contextlib
import json
from pathlib import Path
from typing import Any


def deferred_stop_path(prepared: Any) -> Path | None:
    from .hooks import DEFERRED_STOP_FILE  # noqa: PLC0415

    home = prepared.env.get("OCTRYX_CLAUDE_HOME") or ""
    return Path(home) / "sessions" / prepared.session_key / DEFERRED_STOP_FILE if home else None


def deferred_stop_input(prepared: Any) -> dict[str, Any] | None:
    path = deferred_stop_path(prepared)
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path is not None else None
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def discard_deferred_stop(prepared: Any) -> None:
    path = deferred_stop_path(prepared)
    if path is not None:
        with contextlib.suppress(OSError):
            path.unlink()


def stop_verdict(prepared: Any) -> dict[str, Any]:
    from .hooks import STOP_VERDICT_FILE  # noqa: PLC0415

    path = deferred_stop_path(prepared)
    try:
        data = json.loads((path.parent / STOP_VERDICT_FILE).read_text(encoding="utf-8")) if path else None
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def discard_stop_verdict(prepared: Any) -> None:
    from .hooks import STOP_VERDICT_FILE  # noqa: PLC0415

    path = deferred_stop_path(prepared)
    if path is not None:
        with contextlib.suppress(OSError):
            (path.parent / STOP_VERDICT_FILE).unlink()
