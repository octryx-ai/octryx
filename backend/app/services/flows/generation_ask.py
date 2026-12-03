"""Which model answers the flow generator: the gateway (the default) or, when the person asks for it and the
installation allows it, their own seat. Either one or an explicit refusal; never one in place of the other."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import User
from .generation_refusals import FlowGenerationRefusedError, seat_failed, seat_not_allowed, seat_required
from .generation_setting import seat_generation_allowed

SEAT_TITLE = "Flow from words"
# Per attempt, well below the review's: up to three attempts run inside one HTTP request.
FLOW_SEAT_TIMEOUT_SECONDS = 90


async def generation_ask(db: AsyncSession, *, user: User, workspace_id: str, session_id: str,
                         use_seat: bool = False) -> Any:
    from .generation import gateway_ask

    if not use_seat:
        return await gateway_ask(db, user=user, workspace_id=workspace_id, session_id=session_id)
    if not await seat_generation_allowed(db):
        raise seat_not_allowed()
    return await seat_ask(db, user=user, workspace_id=workspace_id, session_id=session_id)


async def seat_model(db: AsyncSession, workspace_id: str, engine: str) -> str:
    # The engine's default unless the Workspace's seat models leave it out; then its first admitted model of the engine.
    from ..agent_gateway.engine_keys import ENGINE_CODEX
    from ..agent_gateway.review_keys import DEFAULT_MODELS, model_family
    from ..agent_gateway.seat_policy import workspace_seat_decision

    default = DEFAULT_MODELS[engine]
    decision = await workspace_seat_decision(db, workspace_id, codex=engine == ENGINE_CODEX)
    if not decision.allowed or not decision.models or default in decision.models:
        return default  # a closed seat is refused at dispatch, with the policy's own reason
    admitted = [str(model) for model in decision.models]
    for model in admitted:
        if model_family(model) == engine:
            return model
    raise seat_required("seat_model_not_admitted", admitted=admitted)


async def seat_ask(db: AsyncSession, *, user: User, workspace_id: str, session_id: str) -> Any:
    from ..agent_gateway.engine_policy import effective_engine
    from ..agent_gateway.review_keys import ROUTE_SEAT
    from ..devices.seat_call import FLOW_GENERATION_PURPOSE, SeatCallError, person_seat, seat_call
    from ..workflow_runs.model_usage import record_model_usage
    from ..workflow_runs.review.model import answer_object, call_usage
    from ..workflow_runs.review.seat import SEAT_PROVIDERS
    from .generation import DISPATCH_OWNER

    engine = (await effective_engine(db, user_id=user.id, workspace_id=workspace_id)).engine
    model = await seat_model(db, workspace_id, engine)
    found = await person_seat(db, user, engine=engine)
    if isinstance(found, str):
        raise seat_required(found)
    device, folder = found
    recorded = [0]  # calls of this generation already recorded: a later refusal keeps them

    async def ask(system: str, message: str) -> Any:
        try:
            answered = await seat_call(db, person=user, device=device, folder=folder, project_id=workspace_id,
                                       system=system, user=message, model=model, engine=engine,
                                       purpose=FLOW_GENERATION_PURPOSE, title=SEAT_TITLE,
                                       timeout=FLOW_SEAT_TIMEOUT_SECONDS)
        except SeatCallError as error:
            raise seat_failed(error.reason, error.state, after_calls=recorded[0] > 0) from None
        usage = call_usage(answered.model, SEAT_PROVIDERS.get(engine, "seat"), ROUTE_SEAT,
                           answered.usage["input_tokens"], answered.usage["output_tokens"], route=ROUTE_SEAT)
        await record_model_usage(db, session_id=session_id, user_id=user.id, usage=usage, owner=DISPATCH_OWNER,
                                 request_id=f"{DISPATCH_OWNER}:{uuid.uuid4().hex}")
        recorded[0] += 1
        return answer_object(answered.text)

    return ask


__all__ = ["FLOW_SEAT_TIMEOUT_SECONDS", "FlowGenerationRefusedError", "generation_ask", "seat_ask", "seat_model"]
