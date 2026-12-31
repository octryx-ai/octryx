"""The handoff policy as the Workspace's gateway settings show it: the value in force and where it comes from."""

from __future__ import annotations

from typing import Any

from ..work_claims.handoff_policy import (
    DEFAULT_HANDOFF_POLICY,
    HandoffPolicy,
    HandoffPolicyError,
    stored_handoff_policy,
)


def handoff_policy_from_config(config: Any) -> tuple[HandoffPolicy, str]:
    try:
        stored = stored_handoff_policy(config)
    except HandoffPolicyError:
        stored = None
    return (stored, "workspace") if stored is not None else (DEFAULT_HANDOFF_POLICY, "default")


__all__ = ["handoff_policy_from_config"]
