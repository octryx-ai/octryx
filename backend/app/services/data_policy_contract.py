"""The stored ``data_policy`` section of a Workspace or session: its keys, how it is read and why it is refused."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

DATA_POLICY_CONFIG_KEY = "data_policy"
DATA_POLICY_CLASSIFICATION_FIELD = "classification"
# Set by the admin config path when an admin clears the classification: never refilled by a default.
DATA_POLICY_CLASSIFICATION_CLEARED_FIELD = "classification_cleared"

# Where the effective classification came from. Closed: these reach evidence.
CLASSIFICATION_SOURCE_PROJECT_CONFIG = "project_config"
CLASSIFICATION_SOURCE_SESSION_RAISE = "session_raise"
CLASSIFICATION_SOURCE_UNRESOLVED = "unresolved"

# Fixed denial codes for a classification that cannot be used.
DENIAL_WORKSPACE_CLASS_MISSING = "workspace_data_classification_missing"
DENIAL_WORKSPACE_CLASS_UNKNOWN = "workspace_data_classification_unknown"
DENIAL_SESSION_CLASS_UNKNOWN = "session_data_classification_unknown"


def normalized_classification(value: Any) -> str:
    # Lowercased only; whether the level exists is the level registry's answer.
    return str(value or "").strip().lower()


def declared_classification(section: Any) -> str:
    if not isinstance(section, Mapping):
        return ""
    return normalized_classification(section.get(DATA_POLICY_CLASSIFICATION_FIELD))


__all__ = [
    "CLASSIFICATION_SOURCE_PROJECT_CONFIG",
    "CLASSIFICATION_SOURCE_SESSION_RAISE",
    "CLASSIFICATION_SOURCE_UNRESOLVED",
    "DATA_POLICY_CLASSIFICATION_CLEARED_FIELD",
    "DATA_POLICY_CLASSIFICATION_FIELD",
    "DATA_POLICY_CONFIG_KEY",
    "DENIAL_SESSION_CLASS_UNKNOWN",
    "DENIAL_WORKSPACE_CLASS_MISSING",
    "DENIAL_WORKSPACE_CLASS_UNKNOWN",
    "declared_classification",
    "normalized_classification",
]
