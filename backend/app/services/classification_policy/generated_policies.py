"""The Cedar policies a classification version generates, and what they change against another version."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..data_classification.level_catalog import content_registry
from ..data_classification.levels import candidate_registry
from ..data_classification.policy_preview import effect_policies
from ..data_classification.policy_version_content import content_policy
from ..policy_engine.translator import matrix_policies


def generated_policies(content: Mapping[str, Any]) -> list[dict[str, str]]:
    with candidate_registry(content_registry(content)):
        generated = [{"id": item.policy_id, "text": item.text} for item in matrix_policies(content_policy(content))]
    return generated + effect_policies(content)


def policy_diff(before: Mapping[str, Any], after: Mapping[str, Any]) -> dict[str, list[str]]:
    old = {item["id"]: item["text"] for item in generated_policies(before)}
    new = {item["id"]: item["text"] for item in generated_policies(after)}
    return {
        "added": sorted(set(new) - set(old)),
        "removed": sorted(set(old) - set(new)),
        "changed": sorted(key for key in set(old) & set(new) if old[key] != new[key]),
    }


__all__ = ["generated_policies", "policy_diff"]
