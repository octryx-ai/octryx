"""The Workspace setting that says who approves a specification: the product owner, or a passed review."""

from __future__ import annotations

from typing import Any

RULE_PRODUCT_OWNER = "product_owner"
RULE_REVIEW_PASSED = "review_passed"
SPEC_APPROVAL_CONFIG_KEY = "spec_approval"
SPEC_APPROVAL_VALUES = (RULE_PRODUCT_OWNER, RULE_REVIEW_PASSED)


def normalize_spec_approval(value: Any) -> str:
    found = str(value or "").strip()
    if found not in SPEC_APPROVAL_VALUES:
        raise ValueError(f"spec_approval: one of {', '.join(SPEC_APPROVAL_VALUES)}")
    return found


__all__ = ["RULE_PRODUCT_OWNER", "RULE_REVIEW_PASSED", "SPEC_APPROVAL_CONFIG_KEY", "SPEC_APPROVAL_VALUES",
           "normalize_spec_approval"]
