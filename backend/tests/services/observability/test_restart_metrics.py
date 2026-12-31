"""What a scrape shows around a restart: the worker's own health run, declared component states and a stopped
scheduler."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services.observability import health_checks
from app.services.observability.health_worker_checks import scheduler_checks
from app.services.observability.metrics_render import _health_lines, render_worker_metrics

STATES = ("ok", "degraded", "error", "unknown", "disabled")


@pytest.fixture(autouse=True)
def _no_health_run():
    health_checks.forget_platform_health_checks()
    yield
    health_checks.forget_platform_health_checks()


def _check(status: str) -> dict[str, object]:
    return {"status": status, "response_time_ms": 0, "error": None}


def _no_database():
    raise AssertionError("a scrape must not open a database session")


@pytest.mark.asyncio
async def test_a_restarted_worker_shows_no_health_until_its_first_run_and_then_that_run() -> None:
    before = await render_worker_metrics(_no_database)
    assert "# TYPE octryx_platform_health_checked_timestamp_seconds gauge" in before
    assert "\noctryx_platform_health_checked_timestamp_seconds " not in before
    assert "octryx_platform_health_status{" not in before

    health_checks._remember({"database": _check("ok"), "task_queue_dispatcher": _check("error")})
    after = await render_worker_metrics(_no_database)
    assert "\noctryx_platform_health_checked_timestamp_seconds " in after
    assert 'octryx_platform_health_status{status="error"} 1' in after
    assert 'octryx_platform_component_health{component="task_queue_dispatcher",status="error"} 1' in after


@pytest.mark.parametrize("status", STATES)
def test_every_component_state_is_the_one_current_series(status: str) -> None:
    lines = _health_lines({"retention_worker": _check(status)}, None, None)
    current = [line for line in lines if line.startswith("octryx_platform_component_health{") and line.endswith(" 1")]
    assert current == [f'octryx_platform_component_health{{component="retention_worker",status="{status}"}} 1']


def test_a_component_disabled_in_this_process_is_not_reported_as_failed() -> None:
    lines = _health_lines({"scheduler": _check("disabled"), "retention_worker": _check("unknown"),
                           "database": _check("ok")}, None, None)
    samples = [line for line in lines if line.startswith("connector_health{")]
    assert samples == ['connector_health{component="database"} 1', 'connector_health{component="retention_worker"} 0']


@pytest.mark.parametrize(("scheduler", "status", "error"), [
    (SimpleNamespace(running=True), "ok", None),
    (SimpleNamespace(running=False), "error", "Scheduler is not running"),
    (None, "error", "Scheduler is not initialized"),
])
def test_only_a_running_scheduler_is_ok(scheduler, status, error) -> None:
    check = scheduler_checks(SimpleNamespace(scheduler=scheduler))["scheduler"]
    assert (check["status"], check["error"]) == (status, error)
