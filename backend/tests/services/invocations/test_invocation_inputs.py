from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services.workspace_integrations.invocations.inputs import (
    MAX_INPUT_BYTES,
    InputError,
    bounded_input,
    checked_against,
)
from app.services.workspace_integrations.invocations.run_input import invocation_input_of, invocation_prompt

SCHEMA = {"ticket": {"type": "string", "required": True}, "priority": {"type": "integer"}}


def test_a_declared_schema_takes_matching_input():
    assert checked_against(SCHEMA, {"ticket": "SHOP-101", "priority": 2}) == {"ticket": "SHOP-101", "priority": 2}
    assert checked_against(None, {"anything": [1]}) == {"anything": [1]}


@pytest.mark.parametrize(("value", "code"), [
    ({}, "input_missing"),
    ({"ticket": 7}, "input_wrong_type"),
    ({"ticket": "SHOP-1", "priority": True}, "input_wrong_type"),
    ({"ticket": "SHOP-1", "extra": 1}, "input_unknown_field"),
])
def test_a_declared_schema_refuses_what_does_not_fit(value, code):
    with pytest.raises(InputError) as refused:
        checked_against(SCHEMA, value)
    assert refused.value.code == code


def test_the_input_is_an_object_of_bounded_size():
    with pytest.raises(InputError):
        bounded_input(["not", "an", "object"])
    with pytest.raises(InputError):
        bounded_input({"text": "x" * (MAX_INPUT_BYTES + 1)})
    assert bounded_input(None) == {}


def test_an_action_run_of_an_invocation_carries_its_input_beside_the_instruction():
    run = SimpleNamespace(trigger_type="invocation", input_={"invocation_input": {"ticket": "SHOP-101"}})
    prompt = invocation_prompt("Triage the ticket.", run)
    assert prompt.startswith("Triage the ticket.") and "SHOP-101" in prompt and "untrusted" in prompt.lower()
    manual = SimpleNamespace(trigger_type="manual", input_={"invocation_input": {"ticket": "SHOP-101"}})
    assert invocation_input_of(manual) is None and invocation_prompt("Triage.", manual) == "Triage."
