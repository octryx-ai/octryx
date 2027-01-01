"""Default change of a worker's trust score per event; a stored setting overrides each one."""

from __future__ import annotations

DEFAULT_TRUST_DELTAS = {
    "success": 0.05,
    "failure": -0.1,
    "unnecessary_escalation": -0.08,
    "correct_escalation": 0.03,
    "human_overridden": -0.05,
    "human_approved": 0.02,
}

__all__ = ["DEFAULT_TRUST_DELTAS"]
