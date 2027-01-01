"""Manifests of integrations a host ships itself: what they do, what they may read and how they are configured.

A manifest is a description. It loads no code and grants nothing. Every refused value raises ``ValueError``.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from .manifest import ID_PATTERN, VERSION_PATTERN

_SETTING_KEY = re.compile(r"[a-z][a-z0-9_]{0,63}")
_KINDS: dict[str, type] = {"string": str, "integer": int, "boolean": bool}
_MAX_ENTRIES = 50
_MAX_STRING = 4000
_MAX_INTEGER = 2**53 - 1  # the largest integer every JSON reader keeps exact


def _check_text(value: object, field: str, limit: int) -> None:
    if type(value) is not str:
        raise ValueError(f"{field} must be text.")
    if len(value) > limit:
        raise ValueError(f"{field} is at most {limit} characters.")
    if any(char == "\x00" or "\ud800" <= char <= "\udfff" for char in value):
        raise ValueError(f"{field} contains characters that cannot be stored.")


def _check_title(value: object, field: str) -> None:
    _check_text(value, field, 120)
    if not value or value != str(value).strip():
        raise ValueError(f"{field} must not be blank or padded with spaces.")


def _check_dotted(value: object, field: str) -> None:
    _check_text(value, field, 80)
    if not ID_PATTERN.fullmatch(str(value)):
        raise ValueError(f"{field} must be a dotted name in a-z, 0-9 and '-', e.g. 'review.check'.")


def _check_tuple(value: object, field: str) -> None:
    if not isinstance(value, tuple):
        raise ValueError(f"{field} must be a tuple.")
    if len(value) > _MAX_ENTRIES:
        raise ValueError(f"{field} has at most {_MAX_ENTRIES} entries.")


def _check_names(value: Any, field: str) -> None:
    _check_tuple(value, field)
    for name in value:
        _check_dotted(name, f"An entry of {field}")
    if len(set(value)) != len(value):
        raise ValueError(f"{field} must not repeat an entry.")


@dataclass(frozen=True, slots=True)
class Setting:
    """One public option. Settings are shown to users, so they never hold a credential."""

    key: str
    kind: str
    label: str
    default: str | int | bool

    def __post_init__(self) -> None:
        if type(self.key) is not str or not _SETTING_KEY.fullmatch(self.key):
            raise ValueError("A setting key has 1 to 64 characters in a-z, 0-9 and '_' and starts with a letter.")
        if type(self.kind) is not str or self.kind not in _KINDS:
            raise ValueError(f"The kind of setting '{self.key}' must be one of: {', '.join(_KINDS)}.")
        _check_title(self.label, f"The label of setting '{self.key}'")
        self.check(self.default)

    def check(self, value: Any) -> None:
        """Refuse a value of another kind. Nothing is converted, and the message does not repeat the value."""
        if type(value) is not _KINDS[self.kind]:
            raise ValueError(f"Setting '{self.key}' must be of kind {self.kind}.")
        if self.kind == "string":
            _check_text(value, f"Setting '{self.key}'", _MAX_STRING)
        elif self.kind == "integer" and not -_MAX_INTEGER <= value <= _MAX_INTEGER:
            raise ValueError(f"Setting '{self.key}' is outside the supported integer range.")

    def as_dict(self) -> dict[str, Any]:
        return {"key": self.key, "kind": self.kind, "label": self.label, "default": self.default}


@dataclass(frozen=True, slots=True)
class IntegrationManifest:
    key: str
    name: str
    version: str
    capabilities: tuple[str, ...]
    permissions: tuple[str, ...]
    settings: tuple[Setting, ...] = ()
    description: str = ""

    def __post_init__(self) -> None:
        _check_dotted(self.key, "key")
        _check_title(self.name, "name")
        _check_text(self.version, "version", 40)
        if not self.version.isascii() or not VERSION_PATTERN.fullmatch(self.version):
            raise ValueError("version is semantic: MAJOR.MINOR.PATCH.")
        _check_text(self.description, "description", 1000)
        _check_names(self.capabilities, "capabilities")
        if not self.capabilities:
            raise ValueError("capabilities must name at least one entry.")
        _check_names(self.permissions, "permissions")
        _check_tuple(self.settings, "settings")
        if not all(isinstance(setting, Setting) for setting in self.settings):
            raise ValueError("settings must contain Setting entries.")
        if len({setting.key for setting in self.settings}) != len(self.settings):
            raise ValueError("settings must not repeat a key.")

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key, "name": self.name, "version": self.version, "description": self.description,
            "capabilities": list(self.capabilities), "permissions": list(self.permissions),
            "settings": [setting.as_dict() for setting in self.settings],
        }

    @property
    def digest(self) -> str:
        """SHA-256 over the whole manifest. Hosts store it as consent, so its encoding must stay stable."""
        encoded = json.dumps(self.as_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        return hashlib.sha256(encoded.encode("ascii")).hexdigest()

    def configure(self, values: dict[str, Any]) -> dict[str, str | int | bool]:
        """Return every declared setting, taking the default where ``values`` has none."""
        if not isinstance(values, dict):
            raise ValueError("Settings must be a mapping.")
        declared = [setting.key for setting in self.settings]
        if set(values) - set(declared):
            raise ValueError(f"Unknown setting. Declared settings: {', '.join(declared) or 'none'}.")
        result = {setting.key: values.get(setting.key, setting.default) for setting in self.settings}
        for setting in self.settings:
            setting.check(result[setting.key])
        return result


class IntegrationCatalog:
    """The fixed set of manifests a host offers, one per key."""

    def __init__(self, manifests: Iterable[IntegrationManifest]) -> None:
        entries: dict[str, IntegrationManifest] = {}
        for manifest in manifests:
            if not isinstance(manifest, IntegrationManifest):
                raise ValueError("A catalog contains only integration manifests.")
            if manifest.key in entries:
                raise ValueError(f"Integration '{manifest.key}' is listed more than once.")
            entries[manifest.key] = manifest
        self._entries = dict(sorted(entries.items()))

    def all(self) -> tuple[IntegrationManifest, ...]:
        return tuple(self._entries.values())

    def get(self, key: str) -> IntegrationManifest | None:
        return self._entries.get(key)


__all__ = ["IntegrationCatalog", "IntegrationManifest", "Setting"]
