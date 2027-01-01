"""The hooks every ORM session has, whatever engine it is bound to."""

from __future__ import annotations

from ..metrics import hook as metrics_hook
from . import naive_datetimes, read_filter


def install_session_hooks() -> None:
    metrics_hook.install()  # counts committed agent rows for /metrics (metrics/hook.py)
    read_filter.install()
    naive_datetimes.install()


__all__ = ["install_session_hooks"]
