"""The shared REST listing belongs to the REST connector: Knowledge reads through it without the Work adapter."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

BACKEND = Path(__file__).resolve().parents[3]
WITHOUT_WORK_ADAPTER = """
import importlib, sys

BLOCKED = "app.services.secure_work.custom_rest"

class Absent:
    def find_spec(self, name, path=None, target=None):
        if name == BLOCKED or name.startswith(BLOCKED + "."):
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)
        return None

sys.meta_path.insert(0, Absent())
importlib.import_module(sys.argv[1])
assert not [name for name in sys.modules if name.startswith(BLOCKED)]
"""
PROJECT = "workspace-1"


@pytest.mark.parametrize("module", [
    "app.services.rest_connector.intake_listing",
    "app.services.knowledge.sources.sync.owner_rules",
    "app.services.knowledge.sources.sync.rest_connection",
    "app.services.knowledge.sources.sync.rest_source",
])
def test_the_module_loads_first_and_without_the_work_adapter(module: str) -> None:
    done = subprocess.run([sys.executable, "-c", WITHOUT_WORK_ADAPTER, module], cwd=BACKEND, capture_output=True,
                          text=True, timeout=110, check=False)
    assert done.returncode == 0, done.stderr[-2000:]


@pytest.fixture
def listing():
    from app.services.rest_connector import intake_listing

    return intake_listing


@pytest.fixture
def call(listing) -> dict:
    operation = SimpleNamespace(op_key="list_docs", llm_name=None, records_path="items", parameters=[],
                                params_overlay={})
    return {"definition": SimpleNamespace(id="d1", key="desk"), "operation": operation,
            "context": listing.IntakeCallContext(user_id="u1", project_id=PROJECT, db=None), "arguments": {"q": "x"}}


def _answering(monkeypatch, listing, *answers: dict) -> list[dict]:
    calls: list[dict] = []

    async def run_operation(_db, **kwargs):
        calls.append(kwargs)
        return answers[len(calls) - 1]

    monkeypatch.setattr(listing, "run_operation", run_operation)
    return calls


async def test_pages_are_read_through_the_patchable_executor(monkeypatch, listing, call) -> None:
    calls = _answering(monkeypatch, listing,
                       {"data": {"items": [{"id": 1}]}, "next_cursor": "c2", "dropped_out_of_scope": 2},
                       {"data": {"items": [{"id": 2}]}, "dropped_out_of_scope": 1})
    page = await listing.read_pages(None, **call, max_items=10, max_pages=5)
    assert (page.records, page.complete, page.dropped, page.pages) == ([{"id": 1}, {"id": 2}], True, 3, 2)
    assert [entry["params"] for entry in calls] == [{"q": "x"}, {"q": "x", "cursor": "c2"}]
    assert all(entry["context"].project_ids == [PROJECT] for entry in calls)


@pytest.mark.parametrize("bounds", [{"max_items": 10, "max_pages": 1}, {"max_items": 1, "max_pages": 5}])
async def test_a_bounded_listing_is_never_complete(monkeypatch, listing, call, bounds) -> None:
    _answering(monkeypatch, listing, {"data": {"items": [{"id": 1}, {"id": 2}]}, "next_cursor": "c2"})
    page = await listing.read_pages(None, **call, **bounds)
    assert page.complete is False and len(page.records) == min(2, bounds["max_items"])


@pytest.mark.parametrize(("category", "refused"), [("egress_refused", True), ("http_error", False)])
async def test_a_failed_call_raises_the_neutral_intake_error(monkeypatch, listing, call, category, refused) -> None:
    from app.services.secure_work.intake.errors import IntakeSourceError

    _answering(monkeypatch, listing, {"error": "no", "code": category, "run": {"http_status": 502}})
    with pytest.raises(IntakeSourceError) as raised:
        await listing.call_read(None, **call)
    assert (raised.value.code, raised.value.http_status) == (f"custom_rest_{category}", 502)
    assert raised.value.refusal is refused


@pytest.mark.parametrize(("grants", "role", "code"), [
    ([], None, "custom_rest_role_not_granted"),
    ([{"role": "agent", "scope": {"group": "G1"}}], None, "custom_rest_role_required"),
    ([{"role": "agent", "workspace_id": "another"}], "agent", "custom_rest_role_not_granted"),
])
def test_an_ungranted_or_unnamed_role_is_refused(listing, grants, role, code) -> None:
    from app.services.secure_work.intake.errors import IntakeSourceError

    operation = SimpleNamespace(grants=grants, parameters=[], params_overlay={}, op_key="list_docs")
    with pytest.raises(IntakeSourceError) as raised:
        listing.acting_role(operation, role, PROJECT)
    assert raised.value.code == code and raised.value.refusal is True
