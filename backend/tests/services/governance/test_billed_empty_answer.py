"""An empty answer is refused, but the usage it reported is billed once; without usage its cost stays unknown."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.agent.runtime.runtime_chat import chat_with_runtime_fallback
from app.agent.runtime.runtime_fallback import RuntimeFallbackError
from app.services.governed_agent_run import model_call as model_call_module
from app.services.governed_agent_run.refusals import RunRefusal

from .test_governed_model_call_accounting import (  # noqa: F401 - ``context`` is a fixture
    MESSAGES,
    USAGE,
    Wire,
    answer,
    context,
    governed,
    ledger,
    runtime,
)

SECRET = "not-a-real-key"
PRIVATE_TEXT = "private upstream text"


def empty(usage: Any, **extra: Any) -> dict[str, Any]:
    return {"content": " ", "tool_calls": None, "usage": usage, **extra}


async def refused_chain(wire: Wire) -> RuntimeFallbackError:
    with pytest.raises(RuntimeFallbackError) as error:
        await chat_with_runtime_fallback([runtime("primary", api_key=SECRET), runtime("backup")], messages=MESSAGES,
                                         tools=None, get_provider_func=wire)
    return error.value


async def test_reported_usage_of_an_empty_answer_is_billed_once(db, context):  # noqa: F811
    wire = Wire(empty(dict(USAGE), model="served-model"), answer())
    call = governed(db, context, wire, runtime("primary"), runtime("backup"))
    with pytest.raises(RunRefusal) as refused:
        await call(MESSAGES, None)
    assert refused.value.error_code == "provider_error"
    assert len(wire.attempt_ids) == 1
    [row] = await ledger(db, context)
    assert (row.id, row.provider, row.model) == (wire.attempt_ids[0], "gateway-primary", "served-model")
    assert (row.tokens_in, row.tokens_out, row.cost, row.cost_status) \
        == (100, 50, Decimal("0.25"), "gateway_reported_cost")
    assert (call.tokens_in, call.tokens_out, call.cost_usd) == (100, 50, Decimal("0.25"))


@pytest.mark.parametrize("usage", [None, {}, {"prompt_tokens": 0, "completion_tokens": 0},
                                   {"prompt_tokens": float("nan")}, {"prompt_tokens": "many"}],
                         ids=["missing", "blank", "zero", "not-finite", "not-a-number"])
async def test_an_empty_answer_without_usage_keeps_an_unknown_cost(db, context, usage):  # noqa: F811
    wire = Wire(empty(usage), answer())
    call = governed(db, context, wire, runtime("primary"), runtime("backup"))
    with pytest.raises(RunRefusal):
        await call(MESSAGES, None)
    assert len(wire.attempt_ids) == 1
    [row] = await ledger(db, context)
    assert (row.id, row.tokens_in, row.cost, row.cost_status) == (wire.attempt_ids[0], 0, Decimal("0"), "cost_unknown")
    assert call.cost_usd == Decimal("0")


async def test_a_failed_billing_write_keeps_the_refusal_and_an_unknown_row(db, context, monkeypatch):  # noqa: F811
    async def broken(**_kwargs):
        raise SQLAlchemyError("ledger down")

    monkeypatch.setattr(model_call_module, "record_usage_event", broken)
    wire = Wire(empty(dict(USAGE)))
    call = governed(db, context, wire, runtime("primary"))
    with pytest.raises(RunRefusal, match="provider_error"):
        await call(MESSAGES, None)
    [row] = await ledger(db, context)
    assert (row.id, row.cost_status) == (wire.attempt_ids[0], "cost_unknown")
    assert call.cost_usd == Decimal("0.25")


async def test_a_billed_empty_answer_reports_no_fallback():
    wire = Wire(empty(dict(USAGE)), answer())
    error = await refused_chain(wire)
    assert len(wire.attempt_ids) == 1
    attempt, halt = error.runtime_attempts
    assert (attempt["error_class"], attempt["retry_decision"], attempt["cost_state"]) \
        == ("empty_output", "final_error", "served")
    assert "fallback_count" not in halt["runtime_recovery"]


async def test_the_refusal_carries_only_accounting_facts():
    usage = {**USAGE, "gateway_evidence": {"note": PRIVATE_TEXT}, "cost_source": PRIVATE_TEXT}
    error = await refused_chain(Wire(empty(usage, reasoning=PRIVATE_TEXT)))
    assert error.billed_answer["usage"] == {"prompt_tokens": 100, "completion_tokens": 50, "cost": 0.25,
                                            "cost_source": ""}
    assert not any(text in repr(vars(error)) for text in (PRIVATE_TEXT, SECRET))
