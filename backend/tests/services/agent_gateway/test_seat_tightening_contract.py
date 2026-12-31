"""The seat tighten-only rule covers every seat setting, and both packages refuse with the same error."""

from __future__ import annotations

import pytest

from app.services import seat_tightening_contract as contract
from app.services.agent_gateway.seat_settings import SEAT_SETTING_KEYS
from app.services.workspace_settings import bounds

# key, tighter value, looser value
CASES = [
    ("seat_mode", "forbidden", "allowed"),
    ("codex_seat_mode", "forbidden", "allowed"),
    ("requires_governed_routing", True, False),
    ("seat_allows_governed_models", False, True),
    ("seat_models", ["model-a"], ["model-a", "model-b"]),
    ("codex_seat_models", ["model-a"], ["model-a", "model-b"]),
    ("codex_seat_models", ["model-a"], None),
]


def test_every_writable_seat_setting_has_a_tighten_only_rule():
    assert {key for key, _, _ in CASES} == set(SEAT_SETTING_KEYS)


@pytest.mark.parametrize("key, tighter, looser", CASES)
def test_loosening_is_refused_and_tightening_or_keeping_passes(key, tighter, looser):
    with pytest.raises(contract.LooseningRefusedError) as refused:
        contract.check_seat_setting(key, tighter, looser)

    assert (refused.value.code, refused.value.path) == ("platform_admin_required", key)
    contract.check_seat_setting(key, looser, tighter)
    contract.check_seat_setting(key, tighter, tighter)
    contract.check_seat_setting(key, looser, looser)


def test_the_workspace_bounds_refuse_with_the_contract_error():
    with pytest.raises(contract.LooseningRefusedError) as refused:
        bounds.check_mcp_allow(allowed=True, own_server=False)

    assert refused.value.code == contract.CODE
    assert bounds.LooseningRefusedError is contract.LooseningRefusedError
    assert bounds.check_seat_setting is contract.check_seat_setting
