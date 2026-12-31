"""What a loaded plugin module contains: its plugin classes and the modules its import pulled in."""

import logging
from collections.abc import Iterable
from types import ModuleType

from octryx_plugins import BasePlugin

log = logging.getLogger(__name__)

# Modules considered safe for plugins to import; the deny list below is reported, not blocked.
_ALLOWED_PLUGIN_IMPORTS: frozenset[str] = frozenset({
    "json", "math", "random", "re", "time", "datetime", "uuid",
    "collections", "itertools", "functools", "operator", "typing",
    "pathlib", "urllib.parse", "hashlib", "base64",
    "logging", "warnings",
})
_DANGEROUS_TOP_LEVEL = frozenset({
    "os", "subprocess", "socket", "urllib", "http", "ftplib", "telnetlib",
    "poplib", "imaplib", "smtplib", "xmlrpc", "multiprocessing", "ctypes",
    "resource", "sys", "importlib", "pkgutil", "runpy",
    "sqlite3", "dbm", "anydbm", "commands", "pickle", "marshal",
})


def dangerous_modules(module_names: Iterable[str]) -> list[str]:
    return [name for name in module_names
            if name not in _ALLOWED_PLUGIN_IMPORTS and name.split(".")[0] in _DANGEROUS_TOP_LEVEL]


def plugin_classes_in(module: ModuleType) -> list[type[BasePlugin]]:
    found = []
    for item_name in dir(module):
        item = getattr(module, item_name)
        if isinstance(item, type) and issubclass(item, BasePlugin) and item is not BasePlugin:
            found.append(item)
            log.info(f"Discovered plugin: {item.__name__}")
    return found


__all__ = ["dangerous_modules", "plugin_classes_in"]
