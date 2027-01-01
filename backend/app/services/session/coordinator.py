from __future__ import annotations

from functools import partial

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ...schemas.operations.coordinator import (
    CoordinatorControlAction,
    CoordinatorControlResponse,
    CoordinatorStateContract,
)
from ..coordinator_contract import load_coordinator_state_contract
from ..coordinator_control import CoordinatorStopActions, apply_coordinator_control
from ..session_contracts.access import require_session_access
from ..session_contracts.turn_end import UnfinishedTurnHandler
from .children.cancel import cancel_children
from .turn_stop import stop_session_turn


async def get_session_coordinator_state_response(
    db: AsyncSession,
    *,
    session_id: str,
    user_id: str,
) -> CoordinatorStateContract:
    await require_session_access(db, session_id=session_id, user_id=user_id)
    payload = await load_coordinator_state_contract(db, session_id=session_id)
    if payload is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return payload


async def apply_session_coordinator_control_response(
    db: AsyncSession,
    *,
    session_id: str,
    user_id: str,
    action: CoordinatorControlAction,
    on_turn_unfinished: UnfinishedTurnHandler,
) -> CoordinatorControlResponse:
    payload = await apply_coordinator_control(
        db,
        session_id=session_id,
        user_id=user_id,
        action=action,
        stop_actions=CoordinatorStopActions(
            stop_turn=partial(stop_session_turn, on_turn_unfinished=on_turn_unfinished),
            cancel_children=cancel_children,
        ),
    )
    return CoordinatorControlResponse(action=action, contract=payload)
