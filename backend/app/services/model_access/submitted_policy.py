"""The shape a submitted ``model_policy`` must have before it is stored as a Workspace's model grant."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .policy import MODEL_POLICY_CONFIG_KEY, stored_aliases
from .stored_types import StoredModelPolicy

ERROR_MODEL_POLICY_INVALID = "model_policy_invalid"
_ALIAS_LISTS = ("allowed_aliases", "denied_aliases")
_ALLOW_ALL = "allow_all_admitted_aliases"
_FIELDS = (*_ALIAS_LISTS, _ALLOW_ALL)


class ModelPolicyShapeError(ValueError):
    def __init__(self, field: str = "") -> None:
        self.code = ERROR_MODEL_POLICY_INVALID
        self.field = f"{MODEL_POLICY_CONFIG_KEY}.{field}" if field else MODEL_POLICY_CONFIG_KEY
        super().__init__(f"{self.field}: {self.code}")


def _alias_list(field: str, value: Any) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(alias, str) and alias.strip() for alias in value):
        raise ModelPolicyShapeError(field)
    return list(dict.fromkeys(alias.strip() for alias in value))


def submitted_model_policy(value: Any, *, stored: Any = None) -> StoredModelPolicy:
    # A field left out keeps what the admission check reads from ``stored``, else it grants nothing. Refused is a
    # submitted value the check would read as a wider grant: no object means "never chosen" (every admitted alias),
    # an unreadable denial means none.
    if not isinstance(value, Mapping):
        raise ModelPolicyShapeError()
    for field in value:
        if field not in _FIELDS:
            raise ModelPolicyShapeError(str(field))
    kept = stored if isinstance(stored, Mapping) else {}
    allow_all = value.get(_ALLOW_ALL, kept.get(_ALLOW_ALL) is True)
    if not isinstance(allow_all, bool):
        raise ModelPolicyShapeError(_ALLOW_ALL)
    allowed, denied = (
        _alias_list(field, value[field]) if field in value else stored_aliases(kept.get(field))
        for field in _ALIAS_LISTS
    )
    return {"allowed_aliases": allowed, "allow_all_admitted_aliases": allow_all, "denied_aliases": denied}


__all__ = ["ERROR_MODEL_POLICY_INVALID", "ModelPolicyShapeError", "submitted_model_policy"]
