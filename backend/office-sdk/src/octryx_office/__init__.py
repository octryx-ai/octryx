"""Optional document engine for Word, spreadsheets and presentations."""

from .engine import IMPORT_ROOT, api
from .engine.package import is_template

__all__ = ["IMPORT_ROOT", "api", "is_template"]
