"""Shared model base and session hooks, installed before the first session even on a models-only import."""

from __future__ import annotations

from .base import Base
from .session_hooks import install_session_hooks
from .workspace_bound import WorkspaceBound

install_session_hooks()

__all__ = ["Base", "WorkspaceBound", "install_session_hooks"]
