"""Which platform process owns a session's turn, and which of those owners are still alive."""

from __future__ import annotations

from typing import Any

from ..runtime_ownership.process_identity import current_process_id as current_turn_owner
from ..runtime_ownership.process_lease import live_process_ids as live_turn_owners


def claim_turn_ownership(session: Any) -> None:
    session.turn_owner_process_id = current_turn_owner()


__all__ = ["claim_turn_ownership", "current_turn_owner", "live_turn_owners"]
