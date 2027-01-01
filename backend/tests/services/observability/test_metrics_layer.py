"""The instrumentation below the database package (app/metrics): active from the first commit of any interpreter, and
it imports nothing else of the application."""

from __future__ import annotations

import ast
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path

import pytest

import app.metrics
from app.metrics.owner_facts import OwnerFact

LAYER = Path(app.metrics.__file__).parent
BACKEND = LAYER.parents[1]

# A script that imports only the models and commits: no service, no /metrics module.
_SCRIPT = """
import json, sys
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.models.runtime.workflow_run import WorkflowRun, WorkflowRunEvent

upper = "app.services.observability.agent_metrics"
loaded_with_models = upper in sys.modules
engine = create_engine("sqlite://")
WorkflowRun.metadata.create_all(engine, tables=[WorkflowRun.__table__, WorkflowRunEvent.__table__])
details = [{"reason": "runtime_failed", "code": "device_turn_error"}, {"reason": "something_new"},
           {"reason": "loop_limit", "cause": "person"}]
with Session(engine, expire_on_commit=False) as session:
    run = WorkflowRun(id="r1", workflow_kind="phased", workflow_key="bug-fix", title="t", requested_by="u1",
                      context={"size_class": {"class": "S"}})
    session.add(run)
    session.commit()
    for detail in details:
        session.add(WorkflowRunEvent(run_id="r1", kind="paused", node_id="fix", detail=detail))
    session.commit()
    run.status = "completed"
    session.commit()
    session.add(WorkflowRun(id="r2", workflow_kind="phased", workflow_key="never", title="t", requested_by="u1"))
    session.flush()
    session.rollback()

from app.metrics import agent_series, maintenance_metrics, workflow_metrics
rows = lambda metric: sorted([*key, value] for key, value in metric.series.items())
early = {"loaded": upper in sys.modules, "started": rows(agent_series.RUNS_STARTED),
         "finished": rows(agent_series.RUNS_FINISHED), "pauses": rows(workflow_metrics.RUN_PAUSES)}

from app.services.observability import agent_metrics, run_quality_metrics
from app.services.workflow_runs.pause_causes import cause_of, metric_reason
expected = sorted([item.get("cause") or cause_of(item["reason"], item)[0], metric_reason(item["reason"], item), 1]
                  for item in details)
print(json.dumps({"loaded_with_models": loaded_with_models, "early": early, "expected": expected,
                  "causes": rows(workflow_metrics.PAUSES_BY_CAUSE), "version": run_quality_metrics.prompt_version(),
                  "cost_labels": [list(key) for key in maintenance_metrics.RUN_COST.series],
                  "rendered": "octryx_run_pauses_total{" in "\\n".join(agent_metrics.render())}))
"""


def test_a_script_that_imports_only_the_models_counts_from_its_first_commit():
    env = {**os.environ, "DATABASE_URL": "sqlite+aiosqlite:///:memory:", "JWT_SECRET": secrets.token_hex(32),
           "ENCRYPTION_KEY": secrets.token_hex(16), "FORCE_SECURE_AUTH_COOKIES": "true"}
    done = subprocess.run([sys.executable, "-c", _SCRIPT], cwd=BACKEND, env=env, capture_output=True,
                          text=True, timeout=120, check=False)
    assert done.returncode == 0, done.stderr[-2000:]
    seen = json.loads(done.stdout.splitlines()[-1])
    assert (seen["loaded_with_models"], seen["early"]["loaded"]) == (False, False)
    assert seen["early"]["started"] == [["bug-fix", "none", 1]]  # the rolled back run never counts
    assert seen["early"]["finished"] == [["bug-fix", "none", "completed", 1]]
    # The run's workflow comes from the row the session holds, resolved without importing the models.
    assert seen["early"]["pauses"] == [["bug-fix", "fix", reason, 1]
                                       for reason in ("loop_limit", "runtime_failed", "something_new")]
    # What only the owners know is applied once they are loaded, fallback causes included.
    assert seen["causes"] == seen["expected"]
    assert seen["cost_labels"] == [["bug-fix", "S", "S", "none", "none", seen["version"]]]
    assert seen["rendered"] is True


@pytest.mark.parametrize("path", sorted(LAYER.glob("*.py")), ids=lambda path: path.name)
def test_the_layer_imports_nothing_else_of_the_application_and_never_queries(path):
    source = path.read_text(encoding="utf-8")
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            assert not [alias.name for alias in node.names if alias.name.split(".")[0] in ("app", "importlib")]
        elif isinstance(node, ast.ImportFrom):
            assert node.level <= 1 and (node.module or "").split(".")[0] not in ("app", "importlib")
    assert "select(" not in source and ".execute(" not in source and "session.get(" not in source


def test_a_count_waits_for_its_owner_once_and_a_broken_one_stops_no_other():
    fact, seen = OwnerFact(), []

    def broken(_source):
        raise ValueError("broken")

    fact.when_provided(broken)
    fact.when_provided(lambda source: seen.append(source()))
    assert fact.current() is None and seen == []
    fact.provide(lambda: "v1")
    assert seen == ["v1"]
    fact.provide(lambda: "v2")  # nothing waits any more
    assert seen == ["v1"]
    fact.when_provided(lambda source: seen.append(source()))
    assert seen == ["v1", "v2"]
