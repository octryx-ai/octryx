"""``work_claims`` holds what the board and the gateway share, so neither imports the other."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from app.services import work_claims
from app.services.agent_gateway.handoff_policy_keys import handoff_policy_from_config
from app.services.work_claims.handoff_policy import (
    DEFAULT_HANDOFF_POLICY,
    MODE_AUTO,
    HandoffPolicyError,
    effective_handoff_policy,
    stored_handoff_policy,
)

SERVICES = Path(work_claims.__file__).parents[1]


def _imported(package: str) -> set[str]:
    names: set[str] = set()
    for path in (SERVICES / package).rglob("*.py"):
        inside = ["app", "services", *path.relative_to(SERVICES).parent.parts]
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                base = inside[:len(inside) - node.level + 1] if node.level else []
                source = ".".join([*base, *([node.module] if node.module else [])])
                names.update(f"{source}.{alias.name}" for alias in node.names)
    return names


@pytest.mark.parametrize(("package", "others"), [
    ("agent_board", ("agent_gateway",)),
    ("agent_gateway", ("agent_board",)),
    ("work_claims", ("agent_board", "agent_gateway", "workflow_runs")),
])
def test_the_shared_claims_package_stays_below_both_owners(package, others):
    imported = _imported(package)
    assert any(name.startswith("app.") for name in imported), "the scan resolved this package's imports"
    for other in others:
        prefix = f"app.services.{other}"
        assert [name for name in sorted(imported) if name == prefix or name.startswith(f"{prefix}.")] == []


def test_an_unset_policy_is_the_default_and_a_stored_one_names_its_source():
    assert stored_handoff_policy({}) is None
    assert handoff_policy_from_config({}) == (DEFAULT_HANDOFF_POLICY, "default")
    config = {"agent_gateway_policy": {"handoff": {"mode": MODE_AUTO}}}
    policy, source = handoff_policy_from_config(config)
    assert (policy.mode, source) == (MODE_AUTO, "workspace") and effective_handoff_policy(config) == policy


def test_an_invalid_stored_policy_raises_when_read_strictly_and_never_applies():
    config = {"agent_gateway_policy": {"handoff": {"mode": "sometimes"}}}
    with pytest.raises(HandoffPolicyError):
        stored_handoff_policy(config)
    assert effective_handoff_policy(config) == DEFAULT_HANDOFF_POLICY
    assert handoff_policy_from_config(config) == (DEFAULT_HANDOFF_POLICY, "default")
