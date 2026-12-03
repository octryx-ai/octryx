"""The adapters a map is built with, in claim order: the first whose matcher takes a file parses it. A new language
adds its adapter here and nowhere else in the shared code."""

from __future__ import annotations

from .adapter import Adapter
from .python import ADAPTER as PYTHON

ADAPTERS: tuple[Adapter, ...] = (PYTHON,)

__all__ = ["ADAPTERS"]
