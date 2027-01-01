"""Counts that wait for their owner (app/metrics/owner_facts.py): bounded, counted exactly once, and holding only the
few bounded facts their labels need, also in a process that never loads the owner."""

from __future__ import annotations

from collections import Counter as Tally
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace

import pytest

from app.metrics import maintenance_metrics, owner_facts, workflow_metrics
from app.metrics.owner_facts import OWNER_NOT_LOADED, OwnerFact, pause_facts

LIMIT = 3
SECRET = "customer text that must not stay in memory"


@pytest.fixture
def no_owner(monkeypatch):
    # Both facts as in a process whose owners were never imported, with a small limit.
    workflow_metrics.reset()
    maintenance_metrics.reset()
    pauses = OwnerFact(owner_facts.pause_labels_without_owner, limit=LIMIT)
    versions = OwnerFact(owner_facts.prompt_version_without_owner, limit=LIMIT)
    with monkeypatch.context() as patched:
        patched.setattr(workflow_metrics, "PAUSE_LABELS", pauses)
        patched.setattr(maintenance_metrics, "PROMPT_VERSION", versions)
        yield SimpleNamespace(pauses=pauses, versions=versions)
        workflow_metrics.reset()
        maintenance_metrics.reset()


def _pause(**detail):
    row = SimpleNamespace(run_id="r1", node_id="fix", kind="paused", detail={"reason": "loop_limit", **detail})
    workflow_metrics.run_event(None, row)()


def _finish(run_id="r1", sessions=("s1", "s2"), **context):
    for session_id in sessions:
        maintenance_metrics.usage(run_id, cost=0.5, list_cost=1.0, session_id=session_id, engine="claude")
    run = SimpleNamespace(id=run_id, workflow_key="bug-fix", workflow_version="3", context=context)
    maintenance_metrics.run_finished(run, 600)()


def _held(value, seen=None):
    # Everything a waiting count keeps alive through its closure.
    seen = {} if seen is None else seen
    if id(value) in seen:
        return seen
    seen[id(value)] = value
    if isinstance(value, dict):
        children = [*value.keys(), *value.values()]
    elif isinstance(value, list | tuple | set | frozenset):
        children = list(value)
    else:
        children = [cell.cell_contents for cell in getattr(value, "__closure__", None) or ()]
    for child in children:
        _held(child, seen)
    return seen


def _versions(metric):
    return {key[-1]: counts[-1] for key, (counts, _total) in metric.series.items()}


def test_an_overflow_counts_the_oldest_at_once_and_the_rest_wait_for_the_owner():
    fact, seen = OwnerFact(lambda: "substitute", limit=2), []
    for index in range(5):
        fact.when_provided(lambda source, index=index: seen.append((index, source())))
    assert seen == [(0, "substitute"), (1, "substitute"), (2, "substitute")]
    assert fact.waiting == 2
    fact.provide(lambda: "v1")
    assert seen[3:] == [(3, "v1"), (4, "v1")] and fact.waiting == 0


def test_a_broken_count_at_the_overflow_stops_no_other_and_is_logged_without_its_text(caplog):
    fact, seen = OwnerFact(lambda: "substitute", limit=1), []

    def broken(_source):
        raise ValueError(SECRET)

    fact.when_provided(broken)
    fact.when_provided(lambda source: seen.append(source()))
    fact.when_provided(lambda source: seen.append(source()))
    assert seen == ["substitute"] and fact.waiting == 1
    assert "ValueError" in caplog.text and SECRET not in caplog.text


def test_a_fact_without_a_substitute_refuses_an_overflow_aloud():
    fact, seen = OwnerFact(limit=1), []
    fact.when_provided(lambda source: seen.append(source()))
    with pytest.raises(OverflowError):
        fact.when_provided(lambda source: seen.append(source()))
    fact.provide(lambda: "v1")
    assert seen == ["v1"]


def test_every_count_is_applied_once_while_threads_race_the_owner():
    workers, each = 8, 400
    fact, seen, start = OwnerFact(lambda: "substitute", limit=50), [], Barrier(workers + 1)

    def work(worker):
        start.wait()
        for index in range(each):
            fact.when_provided(lambda source, key=(worker, index): seen.append((key, source())))

    def own():
        start.wait()
        while len(seen) < 200:  # the owner arrives in the middle of the load
            pass
        fact.provide(lambda: "v1")

    with ThreadPoolExecutor(workers + 1) as pool:
        for done in [*[pool.submit(work, worker) for worker in range(workers)], pool.submit(own)]:
            done.result(timeout=30)
    assert len(seen) == workers * each and set(Tally(key for key, _ in seen).values()) == {1}
    assert {source for _, source in seen} == {"substitute", "v1"} and fact.waiting == 0


def test_pauses_without_an_owner_stay_bounded_and_all_count(no_owner):
    for _ in range(LIMIT + 4):
        _pause()
    assert no_owner.pauses.waiting == LIMIT
    assert workflow_metrics.PAUSES_BY_CAUSE.series == {(OWNER_NOT_LOADED, "loop_limit"): 4}
    assert sum(workflow_metrics.RUN_PAUSES.series.values()) == LIMIT + 4
    no_owner.pauses.provide(lambda reason, _facts: ("agent", reason))
    assert workflow_metrics.PAUSES_BY_CAUSE.series == {(OWNER_NOT_LOADED, "loop_limit"): 4,
                                                       ("agent", "loop_limit"): LIMIT}


def test_finished_runs_without_an_owner_stay_bounded_and_all_count(no_owner):
    for index in range(LIMIT + 2):
        _finish(f"r{index}")
    assert no_owner.versions.waiting == LIMIT
    metrics = (maintenance_metrics.RUN_COST, maintenance_metrics.RUN_LIST_COST, maintenance_metrics.RUN_DURATION,
               maintenance_metrics.RUN_SESSIONS)
    assert [_versions(metric) for metric in metrics] == [{OWNER_NOT_LOADED: 2}] * 4
    no_owner.versions.provide(lambda: "v1")
    assert [_versions(metric) for metric in metrics] == [{OWNER_NOT_LOADED: 2, "v1": LIMIT}] * 4
    [(_, cost)] = [value for key, value in maintenance_metrics.RUN_COST.series.items() if key[-1] == "v1"]
    [(_, sessions)] = [value for key, value in maintenance_metrics.RUN_SESSIONS.series.items() if key[-1] == "v1"]
    assert (cost, sessions) == (LIMIT * 1.0, LIMIT * 2)


def test_a_reset_forgets_what_waits(no_owner):
    _pause()
    _finish()
    workflow_metrics.reset()
    maintenance_metrics.reset()
    assert (no_owner.pauses.waiting, no_owner.versions.waiting) == (0, 0)
    no_owner.pauses.provide(lambda reason, _facts: ("agent", reason))
    no_owner.versions.provide(lambda: "v1")
    assert not workflow_metrics.PAUSES_BY_CAUSE.series and not maintenance_metrics.RUN_COST.series
    _pause()
    _finish()
    assert workflow_metrics.PAUSES_BY_CAUSE.series == {("agent", "loop_limit"): 1}
    assert _versions(maintenance_metrics.RUN_COST) == {"v1": 1}


def test_what_waits_holds_no_raw_detail_no_row_and_no_session_ids(no_owner, monkeypatch):
    held = []
    for fact in (no_owner.pauses, no_owner.versions):
        monkeypatch.setattr(fact, "when_provided", held.append)
    _pause(message=SECRET, evidence=[SECRET], code="x" * 5000, last_failure={"code": "c", "reason": SECRET})
    _finish(sessions=("session-1", "session-2"), size_class={"class": "S" * 5000}, notes=SECRET)
    assert len(held) == 2
    values = [value for count in held for value in _held(count).values()]
    texts = [value for value in values if isinstance(value, str)]
    assert not [value for value in values if isinstance(value, set | SimpleNamespace)]
    assert not {SECRET, "session-1", "session-2"} & set(texts)
    assert max(map(len, texts)) <= 200


@pytest.mark.parametrize(("reason", "detail"), [
    ("loop_limit", {"cause": "person"}),
    ("loop_limit", {"last_failure": {"code": "brand_new", "reason": SECRET}}),
    ("checks_failed", {"last_failure": {}}),
    ("action_failed", {"failure_class": "permission"}),
    ("runtime_failed", {"code": "device_turn_error"}),
    ("runtime_failed", {"code": "device_turn_codex_exit_-15"}),
    ("phase_not_finished", {"code": "phase_not_finished", "uncertain_checks": ["gate:x", "stop:declared_tests"]}),
    ("something_new", {}),
])
def test_the_kept_facts_give_the_owners_labels(reason, detail):
    from app.services.observability.workflow_metrics import pause_labels

    raw = {"reason": reason, "message": SECRET, **detail}
    assert SECRET not in repr(pause_facts(raw))
    assert pause_labels(reason, pause_facts(raw)) == pause_labels(reason, raw)
