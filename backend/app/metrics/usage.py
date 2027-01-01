"""Model calls: which way a call went, whose it was, and what its usage row counts."""

from __future__ import annotations

import contextvars
import hashlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from . import attribution, live_state, maintenance_metrics
from .agent_series import (
    LLM_COST,
    LLM_REQUESTS,
    LLM_SECONDS_METRIC,
    LLM_TOKENS,
    LLM_USAGE_EVENTS,
    SEAT_USAGE_LIST_USD,
    SEAT_USAGE_UNPRICED,
    UNATTRIBUTED,
)
from .session_rows import held_row

# Which way a model call went (label ``route``): the person's seat through the gateway, the independent review, an
# engine runtime chain, or a governed platform model.
ROUTE_GATEWAY, ROUTE_REVIEW, ROUTE_ENGINE_CHAIN, ROUTE_GOVERNED = ("gateway", "review", "engine_chain", "governed")
SEAT_COST_SOURCE = "seat_subscription"
REVIEW_DISPATCH_OWNER = "workflow_run_review"
ENGINE_CHAIN_DISPATCH_OWNER = "engine_runtime_chain"
# The seat call being recorded (route, seconds): set by the seat recorder around its write.
_SEAT_CALL: contextvars.ContextVar[tuple[str, float | None] | None] = contextvars.ContextVar(
    "octryx_seat_call", default=None)

ENGINE_CLAUDE_CODE, ENGINE_CODEX, ENGINE_GOVERNED = "claude_code", "codex", "governed"
ROLE_WORK, ROLE_REVIEW, ROLE_SPEC, ROLE_ENGINE_CHAIN, ROLE_NONE = "work", "review", "spec", "engine_chain", "none"
SPEC_WORKFLOWS = frozenset({"spec-writing"})
_ENGINE_OF_PROVIDER = {"anthropic": ENGINE_CLAUDE_CODE, "anthropic_seat": ENGINE_CLAUDE_CODE,
                       "claude_code": ENGINE_CLAUDE_CODE, "openai": ENGINE_CODEX, "openai_codex_seat": ENGINE_CODEX,
                       "codex": ENGINE_CODEX}


def record_llm_request(provider: str, model: str, outcome: str, seconds: float, route: str = ROUTE_GOVERNED) -> None:
    LLM_REQUESTS.inc(provider=provider, model=model, route=route, outcome=outcome)
    LLM_SECONDS_METRIC.observe(seconds, provider=provider, model=model, route=route)


@contextmanager
def seat_call(route: str, seconds: float | None) -> Iterator[None]:
    token = _SEAT_CALL.set((route, seconds))
    try:
        yield
    finally:
        _SEAT_CALL.reset(token)


def seat_pseudonym(user_id: Any, provider: Any) -> str:
    return hashlib.sha256(f"{user_id or ''}:{provider or ''}".encode()).hexdigest()[:10]


def usage_route(row: Any) -> str:
    if row.dispatch_owner == REVIEW_DISPATCH_OWNER:
        return ROUTE_REVIEW
    if row.dispatch_owner == ENGINE_CHAIN_DISPATCH_OWNER:
        return ROUTE_ENGINE_CHAIN
    if row.cost_source == SEAT_COST_SOURCE:
        seat = _SEAT_CALL.get()
        return seat[0] if seat else ROUTE_GATEWAY
    return ROUTE_GOVERNED


def usage_engine(provider: str | None) -> str:
    return _ENGINE_OF_PROVIDER.get(str(provider or "").lower(), ENGINE_GOVERNED)


def usage_run(row: Any) -> str:
    context = dict(attribution.of(row) or attribution.current() or {})
    return str(context.get("run") or dict(live_state.run_context(row.session_id) or {}).get("run") or "")


def usage_attribution(row: Any, route: str, session: Any = None) -> dict[str, str]:
    context = dict(attribution.of(row) or attribution.current() or {})
    if not context.get("run"):
        context.update(live_state.run_context(row.session_id) or {})
    elif not (context.get("epic") and context.get("workflow") and context.get("workspace")):
        known = live_state.run_details(context["run"])
        context = {**known, **context}
    workflow, role = context.get("workflow") or "", context.get("role") or ""
    if route == ROUTE_REVIEW or role in ("review", "reviewer"):
        role = ROLE_REVIEW
    elif route == ROUTE_ENGINE_CHAIN:
        role = ROLE_ENGINE_CHAIN
    elif not context.get("run"):
        role = ROLE_NONE
    elif workflow in SPEC_WORKFLOWS:
        role = ROLE_SPEC
    else:
        role = ROLE_WORK
    workspace = context.get("workspace") or session_workspace(session, row)
    return {"engine": usage_engine(row.provider), "role": role, "workspace": workspace or "none"}


def session_workspace(session: Any, row: Any) -> str | None:
    if session is None or not row.session_id:
        return None
    chat = held_row(session, row, "sessions", row.session_id)
    return str(chat.__dict__.get("project_id") or "") or None if chat is not None else None


def usage_inserted(session: Any, row: Any) -> Callable[[], None]:
    provider, model, route = row.provider, row.model, usage_route(row)
    tokens = {"input": row.tokens_in, "output": row.tokens_out, "cache_read": row.cache_read_tokens,
              "cache_write": row.cache_creation_tokens}
    cost = float(row.cost or 0)
    # Seat calls never pass the provider wrapper: their recorded usage is the request (ok); a duration comes
    # with the seat call being recorded.
    seat = row.cost_source == SEAT_COST_SOURCE
    seconds = (_SEAT_CALL.get() or (route, None))[1] if seat else None

    who = usage_attribution(row, route, session)
    session_id = str(row.session_id or "")
    run_id = usage_run(row)
    list_cost = None if row.list_cost is None else float(row.list_cost)
    seat_key = seat_pseudonym(row.user_id, provider) if seat else ""

    def count() -> None:
        if session_id:
            live_state.ENGINE_OF_SESSION.put(session_id, who["engine"])
        # The run's cost and sessions, summed at the insert (maintenance metrics; no query at the run's end).
        maintenance_metrics.usage(run_id, cost=cost, list_cost=list_cost, session_id=session_id,
                                  engine=who["engine"])
        LLM_USAGE_EVENTS.inc(model=model, **who)
        if who["role"] == ROLE_NONE:
            UNATTRIBUTED.inc(source="usage")
        for kind, value in tokens.items():
            LLM_TOKENS.inc(int(value or 0), provider=provider, model=model, route=route, type=kind, **who)
        LLM_COST.inc(cost, provider=provider, model=model, route=route)
        if seat:
            if list_cost is None:
                SEAT_USAGE_UNPRICED.inc(provider=provider, model=model)
            else:
                SEAT_USAGE_LIST_USD.inc(list_cost, seat=seat_key, provider=provider, model=model)
            LLM_REQUESTS.inc(provider=provider, model=model, route=route, outcome="ok")
            if seconds is not None:
                LLM_SECONDS_METRIC.observe(seconds, provider=provider, model=model, route=route)

    return count
