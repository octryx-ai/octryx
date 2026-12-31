"""Schedule authors and Action starters read neutral contracts, never the scheduler that runs their work."""

from __future__ import annotations

import pytest

from app.scheduler.dispatch import backend, cron_schedule
from app.scheduler.execution import action_admission, inbound_alert_turn
from app.services import cron_schedules, workspace_glossary
from app.services.action_run_contracts import admission, inbound_alert, start
from app.services.workspace_settings import glossary
from tests.guards._import_cycles import cycles, import_edges, package_of
from tests.guards._import_graph import app_sources, index_sources

CONTRACTS = ("app.services.action_run_contracts", "app.services.cron_schedules", "app.services.workspace_glossary")


@pytest.fixture(scope="module")
def module_edges() -> dict[str, set[str]]:
    index = index_sources(app_sources())
    return {module: import_edges(index, module, module_level_only=False) for module in index.app_modules}


@pytest.fixture(scope="module")
def package_edges(module_edges) -> dict[str, set[str]]:
    graph: dict[str, set[str]] = {}
    for module, targets in module_edges.items():
        source = package_of(module)
        graph.setdefault(source, set()).update(package_of(target) for target in targets if package_of(target) != source)
    return graph


@pytest.mark.parametrize(("source", "target"), [
    ("app.services.automation_schedule_view", "app.scheduler"),
    ("app.services.task_schedule_authoring", "app.scheduler"),
    ("app.services.workspace_integrations", "app.scheduler"),
    ("app.scheduler", "app.services.knowledge"),
    ("app.scheduler", "app.services.inbound_alerts"),
])
def test_the_package_does_not_import_the_other(package_edges, source, target) -> None:
    assert target not in package_edges[source]


def test_the_contracts_are_used_and_in_no_package_cycle(package_edges) -> None:
    cyclic = {package for cycle in cycles(package_edges) for package in cycle}
    assert not cyclic & set(CONTRACTS)
    for contract in CONTRACTS:
        assert any(contract in targets for targets in package_edges.values()), contract


def test_admin_reaches_the_scheduler_only_for_its_runtime_checks(module_edges) -> None:
    reached = {target for module, targets in module_edges.items() if package_of(module) == "app.services.admin"
               for target in targets if package_of(target) == "app.scheduler"}
    assert reached <= {"app.scheduler.coordination.application_status", "app.scheduler.dispatch.workflow_run_binding",
                       "app.scheduler.execution.action_admission"}


def test_the_scheduler_paths_hand_out_the_owners_objects() -> None:
    assert backend.TaskNotRunnableError is start.TaskNotRunnableError
    assert action_admission.ActionAdmissionError is admission.ActionAdmissionError
    assert inbound_alert_turn.inbound_alert_of is inbound_alert.inbound_alert_of
    assert cron_schedule.build_cron_trigger is cron_schedules.build_cron_trigger
    assert glossary.lookup is workspace_glossary.lookup


def test_a_refused_start_keeps_its_words() -> None:
    missing = start.TaskNotRunnableError("a1", start.TASK_NOT_FOUND)
    unplaced = start.TaskNotRunnableError("a1", start.TASK_WORKSPACE_REQUIRED)
    assert str(missing) == "Task a1 not found or inactive"
    assert str(unplaced) == "Task a1 has no Workspace; choose the Workspace this Action runs in"
