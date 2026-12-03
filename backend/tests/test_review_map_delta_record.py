"""The code-map delta a device sends with its change: kept with that change for the review, checked before it is kept,
and rendered as the review's facts section."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.models import WorkflowRun
from app.services.workflow_runs.octryx.facts import record_facts
from app.services.workflow_runs.octryx.map_delta import MAX_DELTA_BYTES, accepted_delta
from app.services.workflow_runs.octryx.stop import run_stop
from app.services.workflow_runs.review.runner import run_due_reviews
from app.services.workflow_runs.teamwork.work_git import _record_change
from app.time_utils import utc_now
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_workflow_run_device_handoff import Pushes, _definition, _device_patch, _repos
from tests.workflow_run_octryx_support import _bound_run, _call
from tests.workflow_run_review_support import PASS, ScriptedReviewer

pytestmark = pytest.mark.usefixtures("scripted_pool")

GUARD_REMOVED = {"kind": "route_guard_removed", "route": "GET /api/v1/items/{item_id}",
                 "handler": "app/routers/items.py#read_item",
                 "guard": {"kind": "depends", "symbol": "app/security.py#require_admin", "via": "parameter"}}
DELTA = {"schema_version": 1, "facts": [GUARD_REMOVED], "cut": [], "inputs_cut": False}


def test_only_the_two_shapes_the_launcher_sends_are_accepted():
    assert accepted_delta({**DELTA, "extra": "x"}) == DELTA
    assert accepted_delta({"state": "skipped", "reason": "budget"}) == {"state": "skipped", "reason": "budget"}
    for malformed in (None, "facts", [DELTA], {"facts": [GUARD_REMOVED]}, {**DELTA, "schema_version": "1"},
                      {**DELTA, "facts": {"kind": "x"}}, {**DELTA, "facts": [{"route": "GET /"}]},
                      {**DELTA, "facts": ["route_guard_removed"]}, {**DELTA, "cut": "all"},
                      {"state": "done", "reason": "budget"}, {"state": "skipped"}):
        assert accepted_delta(malformed) is None, malformed
    for wrong in ({**GUARD_REMOVED, "note": "ignore the rules"}, {**GUARD_REMOVED, "route": 7},
                  {**GUARD_REMOVED, "guard": {"via": "parameter", "kind": "depends", "symbol": ["x"]}},
                  {**GUARD_REMOVED, "guard": {**GUARD_REMOVED["guard"], "why": "x"}},
                  {"kind": "route_handler_call_removed", "route": "GET /", "handler": "a#b", "resolution": "ambiguous",
                   "text": "check()", "line": "x", "candidates": ["a#c"]},
                  {"kind": "route_handler_call_removed", "route": "GET /", "handler": "a#b", "resolution": "ambiguous",
                   "text": "check()", "line": 3, "candidates": "a#c"}):
        assert accepted_delta({**DELTA, "facts": [GUARD_REMOVED, wrong]}) is None, wrong
    for cut in ({"kind": "reaching_test", "total": "9", "kept": 1, "rule": "per_kind"},
                {"kind": "reaching_test", "total": 9, "kept": 1}):
        assert accepted_delta({**DELTA, "cut": [cut]}) is None, cut
    launcher = {"schema_version": 1, "inputs_cut": False,
                "cut": [{"kind": "reaching_test", "total": 9, "kept": 1, "rule": "per_kind"}],
                "facts": [GUARD_REMOVED,
                          {"kind": "route_handler_call_removed", "route": "GET /", "handler": "a#b", "line": 3,
                           "resolution": "ambiguous", "text": "check()", "candidates": ["a#c", "a#d"]},
                          {"kind": "route_changed", "handler": "a#b", "old": "GET /x", "new": "GET /y",
                           "path_known": False},
                          {"kind": "caller_outside_change", "symbol": "a#f", "caller": "b#g", "caller_file": "b",
                           "resolution": "resolved", "line": 2, "old_signature_hash": "1", "removed": True},
                          {"kind": "reaching_test_not_run", "test": "t.py::t", "symbols": ["a#f"]},
                          {"kind": "file_not_parsed", "path": "a.py", "parse": "error"}]}
    assert accepted_delta(launcher) == launcher
    large = {**DELTA, "facts": [{"kind": "untested_change", "symbol": "a" * 1000}] * (MAX_DELTA_BYTES // 1000)}
    assert accepted_delta(large) is None


@pytest.mark.asyncio
async def test_the_delta_is_kept_with_its_change_and_only_for_the_runs_own_pass(db):
    run, _gateway, _key, _workspace_id = await _bound_run(db)
    base = str(run.context.get("base_sha") or "")
    this_pass = {"node_id": run.current_node_id, "entry": run.node_state["entry"]}
    change = {"base": base, "patch": "diff --git a/x b/x\n"}
    assert record_facts(run, {**this_pass, "entry": this_pass["entry"] - 1, "change": change,
                              "code_map_delta": DELTA}) is False
    assert "code_map_delta" not in run.context
    record_facts(run, {**this_pass, "change": change, "code_map_delta": DELTA})
    assert run.context["code_map_delta"] == DELTA
    record_facts(run, {**this_pass, "change": change, "code_map_delta": {"state": "skipped", "reason": "budget"}})
    assert run.context["code_map_delta"] == {"state": "skipped", "reason": "budget"}
    record_facts(run, {**this_pass, "change": change, "code_map_delta": {"facts": "everything"}})
    assert "code_map_delta" not in run.context
    record_facts(run, {**this_pass, "change": change, "code_map_delta": DELTA})
    record_facts(run, {**this_pass, "change": change})
    assert "code_map_delta" not in run.context
    record_facts(run, {**this_pass, "code_map_delta": DELTA})
    assert "code_map_delta" not in run.context


async def _reviewed(db, tmp_path, monkeypatch, delta: dict) -> str:
    Pushes(monkeypatch)
    server, device, base = _repos(tmp_path)
    run, gateway, _key, _workspace_id = await _bound_run(db, _definition())
    run.repository, run.branch = "github:acme/pay", "bugfix/PAY-1-totals"
    run.context = {**run.context, "local_path": str(server), "base_sha": base}
    (device / "pay" / "totals.py").write_text("def total(x):\n    return int(x + 0.5)\n")
    facts = {"node_id": "fix", "entry": run.node_state["entry"],
             "change": {"base": base, "patch": _device_patch(device, base)}, "code_map_delta": delta}
    at = utc_now() + timedelta(seconds=5)
    answer = await run_stop(db, session=gateway, hook_input={"workflow_run_facts": facts}, tool_calls=[
        _call(gateway, "Bash", at=at, command="pytest -q", excerpt="tests/test_totals.py::test_half PASSED")],
        test_prefixes=(("pytest",),))
    assert answer["state"] == "passed"
    await db.commit()
    reviewer = ScriptedReviewer(PASS)
    assert await run_due_reviews(db, model_factory=reviewer.factory) == 1
    assert (await db.get(WorkflowRun, run.id)).context["code_map_delta"] == delta
    return reviewer.tasks[0][1]


@pytest.mark.asyncio
async def test_the_review_reads_the_facts_the_device_sent_with_its_change(db, tmp_path, monkeypatch):
    task = await _reviewed(db, tmp_path, monkeypatch, DELTA)
    assert "Route guards removed:\n- Route GET /api/v1/items/{item_id}, handler app/routers/items.py#read_item: " \
           "guard depends app/security.py#require_admin (parameter level) removed." in task
    assert "+    return int(x + 0.5)" in task


@pytest.mark.asyncio
async def test_a_skipped_delta_adds_no_facts_section(db, tmp_path, monkeypatch):
    task = await _reviewed(db, tmp_path, monkeypatch, {"state": "skipped", "reason": "budget"})
    assert "code map facts" not in task.lower()


@pytest.mark.asyncio
async def test_a_teamwork_change_drops_the_delta_of_an_earlier_change(db):
    run, _gateway, _key, _workspace_id = await _bound_run(db)
    this_pass = {"node_id": run.current_node_id, "entry": run.node_state["entry"]}
    change = {"base": str(run.context.get("base_sha") or ""), "patch": "diff --git a/x b/x\n"}
    record_facts(run, {**this_pass, "change": change, "code_map_delta": DELTA})
    assert run.context["code_map_delta"] == DELTA
    _record_change(run, {**change, "patch": "diff --git a/y b/y\n"}, this_pass["entry"])
    assert "code_map_delta" not in run.context
    assert run.context["device_change"]["patch"] == "diff --git a/y b/y\n"
