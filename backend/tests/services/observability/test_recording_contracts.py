"""What other services record through (counts, run records, team facts) sits below observability: what an owner counts
is rendered, the lower packages depend on no service cycle, and consumers need observability no more."""

from __future__ import annotations

import ast
import importlib
import inspect
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.metrics import (
    check_proposal_metrics,
    correction_metrics,
    device_report_metrics,
    hands_on_metrics,
    knowledge_metrics,
    review_bot_metrics,
    seat_allowance_metrics,
    sync_metrics,
)
from app.services.observability import agent_metrics, metrics_render
from tests.guards._import_cycles import cycles, import_edges, package_of
from tests.guards._import_graph import ModuleIndex, app_sources, index_sources, resolve_relative

UPPER = "app.services.observability"
LOWER = ("app.metrics", "app.services.run_records", "app.services.team_facts")
# What the lower service packages may build on; app.metrics builds on nothing of the application.
FOUNDATION = {"app.metrics": set(), "app.services.run_records": {"app.models", "app.services.redaction_policy",
                                                                 "app.time_utils"},
              "app.services.team_facts": {"app.models", "app.time_utils"}}
# Modules that only pass their owner's public names on.
MOVED = {"device_report_metrics": "app.metrics.device_report_metrics"}
# Modules that stay above and only pass these names on.
MOVED_NAMES = {
    "agent_metrics": {"approval_decided": "app.metrics.row_counts", "on_commit": "app.metrics.hook",
                      "ROUTE_GATEWAY": "app.metrics.usage", "record_llm_request": "app.metrics.usage",
                      "seat_call": "app.metrics.usage", "seat_pseudonym": "app.metrics.usage"},
    "run_quality_metrics": dict.fromkeys(("device_reconnected", "intervention", "stop_not_done"),
                                         "app.metrics.run_friction_metrics"),
    "workflow_metrics": dict.fromkeys(("DEVICE_BUSY_WAIT", "memory_learned"), "app.metrics.workflow_metrics"),
}
# Packages observability reads from; they record at the owners and never import it back.
READ_BY_OBSERVABILITY = ("app.services.decisions", "app.services.devices", "app.services.model_gateway")


def _knowledge_hit() -> None:
    row = SimpleNamespace(tool_name="mcp__octryx-knowledge__knowledge_search", status="success",
                          result={"knowledge_result_count": 2})
    knowledge_metrics.tool_call(row, {}, "codex")()


def _seat_quarter_used() -> None:
    allowance = SimpleNamespace(five_hour_pct=25, five_hour_resets_at=None, seven_day_pct=None, seven_day_resets_at=None)
    seat_allowance_metrics.observe("codex", allowance, at=datetime(2026, 1, 1, tzinfo=UTC))


# Recording at the owner -> (series, labels, value) an operator reads at /metrics.
RECORDED: dict[str, tuple[Callable[[], None], tuple[str, str, str]]] = {
    "check_proposal": (lambda: check_proposal_metrics.count("none", "test", "proposed"),
                       ("octryx_check_proposals_total", 'workspace="none",kind="test",state="proposed"', "1")),
    "correction": (lambda: correction_metrics.CAPTURED.inc(source="review"),
                   ("octryx_corrections_captured_total", 'source="review"', "1")),
    "device_report": (lambda: device_report_metrics.device_change_reported({"attempts": 2}),
                      ("octryx_device_change_retried_total", 'outcome="recovered"', "1")),
    "hands_on": (lambda: hands_on_metrics.count_invalid("base_failed"),
                 ("octryx_hands_on_scenario_invalid_total", 'reason="base_failed"', "1")),
    "knowledge": (_knowledge_hit, (
        "octryx_knowledge_queries_total",
        'tool="knowledge_search",outcome="hit",phase="none",workflow="none",engine="codex",workspace="none"', "1")),
    "review_bot": (lambda: review_bot_metrics.count_trigger("webhook", "github", "started"), (
        "octryx_pr_review_bot_triggers_total",
        'trigger="webhook",provider="github",outcome="started",reason="none"', "1")),
    "seat_allowance": (_seat_quarter_used,
                       ("octryx_seat_allowance_used_ratio", 'engine="codex",window="5h"', "0.25")),
    "sync": (lambda: sync_metrics.record_run(kind="jira", window="full", outcome="ok", items=3),
             ("octryx_sync_items_total", 'kind="jira",window="full"', "3")),
}


@pytest.fixture
def _empty_metrics():
    owners = (agent_metrics, sync_metrics, seat_allowance_metrics)
    for owner in owners:
        owner.reset()
    yield
    for owner in owners:
        owner.reset()


@pytest.mark.asyncio
@pytest.mark.parametrize("area", sorted(RECORDED))
async def test_what_an_owner_records_is_rendered_for_the_scrape(area, _empty_metrics, monkeypatch):
    async def no_queue(_scheduler):
        return None

    monkeypatch.setattr(metrics_render, "_redis_queue_depth", no_queue)
    render = metrics_render.render_prometheus_metrics
    unused = dict.fromkeys(inspect.signature(render).parameters)  # the workers and the database are not read
    record, (series, labels, value) = RECORDED[area]
    line = f"{series}{{{labels}}} {value}"

    assert line not in (await render(**unused)).splitlines()
    record()
    assert (await render(**unused)).splitlines().count(line) == 1


def test_every_series_has_one_definition():
    names = Counter(metric.name for metric in (*agent_metrics.METRICS, *sync_metrics.METRICS))
    assert [name for name, count in names.items() if count > 1] == []


@pytest.fixture(scope="module")
def index() -> ModuleIndex:
    return index_sources(app_sources())


@pytest.mark.parametrize(("earlier", "owner"), sorted(MOVED.items()))
def test_a_forwarding_module_gives_the_owners_objects(earlier, owner):
    upper, lower = importlib.import_module(f"{UPPER}.{earlier}"), importlib.import_module(owner)
    assert upper.__all__
    assert [name for name in upper.__all__ if getattr(upper, name) is not getattr(lower, name)] == []


@pytest.mark.parametrize(("earlier", "names"), sorted(MOVED_NAMES.items()))
def test_a_module_that_stays_passes_the_owners_names_on(earlier, names):
    upper = importlib.import_module(f"{UPPER}.{earlier}")
    assert [name for name, owner in names.items()
            if getattr(upper, name) is not getattr(importlib.import_module(owner), name)] == []


@pytest.mark.parametrize("package", LOWER)
def test_a_lower_package_builds_only_on_its_foundation(index, package):
    targets = {package_of(edge) for module in index.app_modules if package_of(module) == package
               for edge in import_edges(index, module, module_level_only=False)}
    assert targets - {package, "app", "app.services"} <= FOUNDATION[package]


@pytest.mark.parametrize("package", READ_BY_OBSERVABILITY)
def test_a_package_observability_reads_never_imports_it_back(index, package):
    modules = [module for module in index.app_modules if package_of(module) == package]
    assert modules
    assert [(module, edge) for module in modules for edge in import_edges(index, module, module_level_only=False)
            if package_of(edge) == UPPER] == []


def _references(index: ModuleIndex, module: str) -> set[tuple[str, str]]:
    # (observability module, name used of it), whether the name or the module itself is imported.
    found: set[tuple[str, str]] = set()
    tree = index.trees[module]
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom):
            continue
        base = resolve_relative(index, module, node.level, node.module) if node.level else str(node.module)
        if base != UPPER and not base.startswith(UPPER + "."):
            continue
        for alias in node.names:
            if f"{base}.{alias.name}" not in index.trees:
                found.add((base, alias.name))
                continue
            local = alias.asname or alias.name
            found.update((f"{base}.{alias.name}", used.attr) for used in ast.walk(tree) if isinstance(
                used, ast.Attribute) and isinstance(used.value, ast.Name) and used.value.id == local)
    return found


def _owner(source: str, name: str) -> str | None:
    earlier = source.removeprefix(UPPER + ".")
    return MOVED.get(earlier) or MOVED_NAMES.get(earlier, {}).get(name)


def test_observability_leaves_the_package_cycle_once_the_consumers_import_the_owners(index):
    graph: dict[str, set[str]] = {}
    users: dict[str, set[tuple[str, str, str]]] = {}
    for module in index.app_modules:
        package = package_of(module)
        targets = {package_of(edge) for edge in import_edges(index, module, module_level_only=False)} - {package}
        if UPPER in targets:
            targets.discard(UPPER)
            references = _references(index, module)
            targets |= {package_of(owner) for source, name in references if (owner := _owner(source, name))}
            kept = {(module, source, name) for source, name in references if not _owner(source, name)}
            users.setdefault(package, set()).update(kept)
            if kept or not references:
                targets.add(UPPER)
        graph.setdefault(package, set()).update(targets)
    in_a_cycle = {package for cycle in cycles(graph) for package in cycle}
    blockers = {package: sorted(kept) for package, kept in users.items() if kept and package in in_a_cycle}
    assert UPPER not in in_a_cycle, blockers
    assert not in_a_cycle & set(LOWER)


def test_the_closed_lanes_are_the_terminal_states_of_secure_work():
    from app.services.secure_work.external_activity_values import TERMINAL_WORK_STATES
    from app.services.team_facts.work_items import CLOSED_LANES

    assert CLOSED_LANES == TERMINAL_WORK_STATES


class _Job:
    id, session_id, turn_effort = "job-contract", "session-contract", "high"


def _part(part: int, parts: int = 2) -> dict:
    return {"turn_id": "t1", "kind": "token_profile", "part": part, "parts": parts, "prompt_chars": 400,
            "calls": [[5, 0, 1_000, 10, 0]], "tools": [[f"b{part}", "Bash", 4_000, "d", "", 0, 0]]}


@pytest.mark.asyncio
async def test_a_turn_is_returned_when_complete_and_counted_only_by_its_commit(db):
    from sqlalchemy import text

    from app.metrics import token_metrics

    token_metrics.reset()
    await db.execute(text("SELECT 1"))
    assert token_metrics.observe_turn(db, _Job, _part(0)) is None
    turn = token_metrics.observe_turn(db, _Job, _part(1))
    assert turn is not None and turn.measured and len(turn.tools) == 2
    assert not token_metrics.CALLS.series
    await db.rollback()
    assert not token_metrics.CALLS.series
    await db.execute(text("SELECT 1"))
    token_metrics.observe_turn(db, _Job, _part(0, parts=1))
    await db.commit()
    assert list(token_metrics.CALLS.series.values()) == [1]
    token_metrics.reset()


@pytest.mark.asyncio
async def test_a_finished_turn_still_reaches_the_run_memory_and_its_failure_loses_no_count(db, monkeypatch):
    from app.metrics import token_metrics
    from app.services.devices import turn_tokens
    from app.services.workflow_runs import run_memory

    seen = []

    async def failing(_db, session_id, tools):
        seen.append((session_id, [tool.tool for tool in tools]))
        raise RuntimeError("memory down")

    monkeypatch.setattr(run_memory, "large_outputs", failing)
    token_metrics.reset()
    await turn_tokens.observe(db, _Job, _part(0))
    assert seen == []
    await turn_tokens.observe(db, _Job, _part(1))
    assert seen == [("session-contract", ["Bash", "Bash"])]
    await db.commit()
    assert list(token_metrics.CALLS.series.values()) == [2]
    token_metrics.reset()
