"""Data clearance on the model: "cleared up to <level>"."""

from __future__ import annotations

from typing import Any

from ..gateway_contract.alias_catalog import DATA_POLICY_CLASSES
from ..model_gateway.data_policy.classification import DATA_CLASSIFICATION_ORDER, classification_rank

GATEWAY_DRIVER = "litellm_gateway"
CLEARANCE_LEVELS: tuple[str, ...] = tuple(level for level in DATA_CLASSIFICATION_ORDER if level in DATA_POLICY_CLASSES)

ERROR_CLEARANCE_INVALID = "model_catalog_clearance_invalid"


def normalized_clearance(value: Any) -> str | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    level = str(value).strip().lower()
    if level not in CLEARANCE_LEVELS:
        raise ValueError(ERROR_CLEARANCE_INVALID)
    return level


def cleared_for(cleared_up_to: Any, level: str) -> bool:
    cleared, wanted = classification_rank(cleared_up_to), classification_rank(level)
    return cleared is not None and wanted is not None and cleared >= wanted


def _rank(level: Any) -> int:
    rank = classification_rank(level) if level else None
    return -1 if rank is None else rank


def is_raise(before: Any, after: Any) -> bool:
    return _rank(after) > _rank(before)


__all__ = [
    "CLEARANCE_LEVELS",
    "ERROR_CLEARANCE_INVALID",
    "GATEWAY_DRIVER",
    "cleared_for",
    "is_raise",
    "normalized_clearance",
]
