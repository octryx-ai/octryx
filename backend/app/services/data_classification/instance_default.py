"""The Instance's default level for new Workspaces: its vocabulary, the value in force and where it comes from."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ...config import get_settings
from ..config_store.values import get_system_config_value
from ..data_policy_contract import normalized_classification
from .levels import level_registry

SOURCE_UNSET = "unset"

DEFAULT_SET = "set"
DEFAULT_UNSET = "unset"
DEFAULT_INVALID = "invalid"

INSTANCE_DEFAULT_CONFIG_KEY = "knowledge.default_data_classification"
INSTANCE_DEFAULT_NONE = "none"
DEFAULT_SOURCE_ADMIN = "admin"
DEFAULT_SOURCE_ENV = "env"
# No environment value and no admin value: the built-in PRESET_CLASSIFICATION, never reported as an env setting.
DEFAULT_SOURCE_PRESET = "preset"
REASON_CLASSIFICATION_UNKNOWN = "data_classification_unknown"


class ClassificationValueError(ValueError):
    code = REASON_CLASSIFICATION_UNKNOWN


def checked_classification(value: object) -> str | None:
    if value is None:
        return None
    if type(value) is not str:
        raise ClassificationValueError(REASON_CLASSIFICATION_UNKNOWN)
    normalized = normalized_classification(value)
    if not normalized:
        return None
    if normalized not in level_registry():
        raise ClassificationValueError(REASON_CLASSIFICATION_UNKNOWN)
    return normalized


# Defaults work: a fresh installation's Workspaces (a person's private one too) can use their models. An admin's
# stored value, or "none" in the environment, overrides it.
PRESET_CLASSIFICATION = "internal"


def instance_default_classification() -> tuple[str | None, str]:
    value = normalized_classification(get_settings().knowledge_default_data_classification) or PRESET_CLASSIFICATION
    if value == INSTANCE_DEFAULT_NONE:
        return None, DEFAULT_UNSET
    if value not in level_registry():
        return None, DEFAULT_INVALID
    return value, DEFAULT_SET


# The admin-stored default as last read (empty = none stored, or not read yet); synchronous decision points read it
# through :func:`known_instance_default`. Refreshed with the policy runtime and on every read or write of the default.
_known_admin_default: list[tuple[str | None]] = []


def remember_admin_default(value: str | None) -> None:
    _known_admin_default[:] = [(value,)]


def forget_admin_default() -> None:
    _known_admin_default.clear()


def known_instance_default() -> str | None:
    if _known_admin_default:
        return _known_admin_default[0][0]
    return instance_default_classification()[0]


async def instance_default_for(db: AsyncSession) -> tuple[str | None, str, str]:
    result = await _instance_default_for(db)
    if result[2] == DEFAULT_SOURCE_ADMIN:
        remember_admin_default(result[0])
    else:
        forget_admin_default()
    return result


async def _instance_default_for(db: AsyncSession) -> tuple[str | None, str, str]:
    stored = await get_system_config_value(db, INSTANCE_DEFAULT_CONFIG_KEY)
    if stored is not None:
        value = normalized_classification(stored)
        if value == INSTANCE_DEFAULT_NONE:
            return None, DEFAULT_UNSET, DEFAULT_SOURCE_ADMIN
        if value in level_registry():
            return value, DEFAULT_SET, DEFAULT_SOURCE_ADMIN
        return None, DEFAULT_INVALID, DEFAULT_SOURCE_ADMIN
    value, state = instance_default_classification()
    if state == DEFAULT_UNSET:
        return value, state, SOURCE_UNSET
    return value, state, DEFAULT_SOURCE_ENV if environment_names_default() else DEFAULT_SOURCE_PRESET


def environment_names_default() -> bool:
    return bool(normalized_classification(get_settings().knowledge_default_data_classification))


__all__ = [
    "DEFAULT_INVALID",
    "DEFAULT_SET",
    "DEFAULT_SOURCE_ADMIN",
    "DEFAULT_SOURCE_ENV",
    "DEFAULT_SOURCE_PRESET",
    "DEFAULT_UNSET",
    "INSTANCE_DEFAULT_CONFIG_KEY",
    "INSTANCE_DEFAULT_NONE",
    "PRESET_CLASSIFICATION",
    "SOURCE_UNSET",
    "ClassificationValueError",
    "checked_classification",
    "environment_names_default",
    "forget_admin_default",
    "instance_default_classification",
    "instance_default_for",
    "known_instance_default",
    "remember_admin_default",
]
