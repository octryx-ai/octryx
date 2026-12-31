"""The turn-execution contract reads exactly what the session snapshot reads, without the session package."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from app.services import turn_execution_contract as contract
from app.services.session import turn_execution_snapshot as snapshot_owner

_APP = Path(contract.__file__).resolve().parents[1]
_KEY = contract.TURN_EXECUTION_SNAPSHOT_KEY
_VERSION = contract.TURN_EXECUTION_SNAPSHOT_VERSION


def _record(**changes: object) -> dict:
    profile = {"profile_id": "profile-1", "workflow_id": "wf-1", "workflow_key": "review"}
    return {"version": _VERSION, "execution_profile": profile, "gate": {"allowed": True}, **changes}


@pytest.mark.parametrize(
    ("context", "status"),
    [
        (None, "missing"),
        ("text", "missing"),
        ({}, "missing"),
        ({_KEY: []}, "malformed"),
        ({_KEY: _record(version="turn_execution_snapshot.v0")}, "malformed"),
        ({_KEY: _record(execution_profile=[])}, "malformed"),
        ({_KEY: _record(gate=None)}, "malformed"),
        ({_KEY: _record(gate={"allowed": "yes"})}, "malformed"),
        ({_KEY: _record()}, "ok"),
        ({_KEY: _record(gate={"allowed": False})}, "ok"),
    ],
)
def test_the_contract_and_the_session_projection_agree(context, status) -> None:
    read_status, raw = contract.recorded_turn_execution(context)
    projected_status, projected = snapshot_owner.read_turn_execution_snapshot(context)
    identity = contract.recorded_profile_identity(context)

    assert read_status == projected_status == status
    assert (raw is None) == (projected is None) == (status != "ok")
    if projected is None:
        assert identity == contract.RecordedProfileIdentity()
        return
    profile = projected["execution_profile"]
    assert (identity.profile_id, identity.workflow_id, identity.workflow_key) == (
        profile["profile_id"], profile["workflow_id"], profile["workflow_key"],
    ) == ("profile-1", "wf-1", "review")


def test_unsafe_identity_values_are_dropped() -> None:
    profile = {"profile_id": "token=secret", "workflow_id": 7, "workflow_key": " review "}
    identity = contract.recorded_profile_identity({_KEY: _record(execution_profile=profile)})
    assert identity == contract.RecordedProfileIdentity(profile_id=None, workflow_id=None, workflow_key="review")


@pytest.mark.parametrize(
    "path",
    [
        "services/turn_execution_contract.py",
        "agent/runtime/turn_execution_binding.py",
        "services/knowledge/memory/feedback_capture.py",
        "services/knowledge/memory/feedback_query.py",
        "services/product_run_contracts/turn_stamp.py",
    ],
)
def test_contract_readers_do_not_import_the_session_package(path) -> None:
    tree = ast.parse((_APP / path).read_text(encoding="utf-8"))
    modules = [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    assert not [module for module in modules if module.removeprefix("app.services.").split(".")[0] == "session"]
