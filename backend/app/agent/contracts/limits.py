"""The token estimate every model call of the platform shares."""

from __future__ import annotations

from app.runtime_limits import DEFAULT_APPROX_CHARS_PER_TOKEN

APPROX_CHARS_PER_TOKEN = DEFAULT_APPROX_CHARS_PER_TOKEN

__all__ = ["APPROX_CHARS_PER_TOKEN"]
