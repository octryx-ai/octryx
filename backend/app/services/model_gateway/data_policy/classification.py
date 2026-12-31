"""The closed Workspace data classification and the order dispatch compares against."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ...data_classification.level_views import (
    DATA_CLASSIFICATION_LEVELS,
    DATA_CLASSIFICATION_ORDER,
    MODEL_DATA_POLICY_CLASSES,
)
from ...data_classification.levels import level_registry
from ...data_policy_contract import (
    CLASSIFICATION_SOURCE_PROJECT_CONFIG,
    CLASSIFICATION_SOURCE_SESSION_RAISE,
    CLASSIFICATION_SOURCE_UNRESOLVED,
    DATA_POLICY_CLASSIFICATION_CLEARED_FIELD,
    DATA_POLICY_CLASSIFICATION_FIELD,
    DATA_POLICY_CONFIG_KEY,
    DENIAL_SESSION_CLASS_UNKNOWN,
    DENIAL_WORKSPACE_CLASS_MISSING,
    DENIAL_WORKSPACE_CLASS_UNKNOWN,
    declared_classification,
    normalized_classification,
)


def classification_rank(value: Any) -> int | None:
    """Return the sensitivity rank of a classification, or ``None`` if unknown."""

    normalized = normalized_classification(value)
    return level_registry().rank(normalized) if normalized else None


@dataclass(frozen=True, slots=True)
class WorkspaceDataClassification:
    """The effective, server-resolved classification for one dispatch path.
    ``classification`` is empty exactly when ``reason`` says why no usable value exists."""

    classification: str
    source: str
    reason: str

    @property
    def resolved(self) -> bool:
        return bool(self.classification)

    @property
    def rank(self) -> int | None:
        return classification_rank(self.classification) if self.classification else None

    def evidence(self) -> dict[str, Any]:
        """Closed evidence about the classification, never about its contents."""

        return {
            "workspace_data_classification": self.classification,
            "workspace_data_classification_source": self.source,
        }


def unresolved_classification(reason: str) -> WorkspaceDataClassification:
    """A classification that denies, carrying the closed reason it denies for."""

    return WorkspaceDataClassification("", CLASSIFICATION_SOURCE_UNRESOLVED, reason)


# Deny-by-default classification for every path that resolved no project row.
UNRESOLVED_DATA_CLASSIFICATION = unresolved_classification(DENIAL_WORKSPACE_CLASS_MISSING)


def resolve_data_classification(
    *,
    project_data_policy: Any,
    session_data_policy: Any = None,
) -> WorkspaceDataClassification:
    """The effective classification from the project row's ``data_policy``; the session's may only raise it."""

    project_value = declared_classification(project_data_policy)
    if not project_value:
        return unresolved_classification(DENIAL_WORKSPACE_CLASS_MISSING)
    project_rank = classification_rank(project_value)
    if project_rank is None:
        return unresolved_classification(DENIAL_WORKSPACE_CLASS_UNKNOWN)

    session_value = declared_classification(session_data_policy)
    if not session_value:
        return WorkspaceDataClassification(project_value, CLASSIFICATION_SOURCE_PROJECT_CONFIG, "")
    session_rank = classification_rank(session_value)
    if session_rank is None:
        # An unreadable session value is refused rather than ignored: silently
        # continuing on the floor would make a broken writer look configured.
        return unresolved_classification(DENIAL_SESSION_CLASS_UNKNOWN)
    if session_rank <= project_rank:
        # Equal or lower never wins. The project floor is the authority; the
        # session may only tighten it.
        return WorkspaceDataClassification(project_value, CLASSIFICATION_SOURCE_PROJECT_CONFIG, "")
    return WorkspaceDataClassification(session_value, CLASSIFICATION_SOURCE_SESSION_RAISE, "")


__all__ = [
    "CLASSIFICATION_SOURCE_PROJECT_CONFIG",
    "CLASSIFICATION_SOURCE_SESSION_RAISE",
    "CLASSIFICATION_SOURCE_UNRESOLVED",
    "DATA_CLASSIFICATION_LEVELS",
    "DATA_CLASSIFICATION_ORDER",
    "DATA_POLICY_CLASSIFICATION_CLEARED_FIELD",
    "DATA_POLICY_CLASSIFICATION_FIELD",
    "DATA_POLICY_CONFIG_KEY",
    "DENIAL_SESSION_CLASS_UNKNOWN",
    "DENIAL_WORKSPACE_CLASS_MISSING",
    "DENIAL_WORKSPACE_CLASS_UNKNOWN",
    "MODEL_DATA_POLICY_CLASSES",
    "UNRESOLVED_DATA_CLASSIFICATION",
    "WorkspaceDataClassification",
    "classification_rank",
    "declared_classification",
    "normalized_classification",
    "resolve_data_classification",
    "unresolved_classification",
]
