"""The issue cache is short-lived, bounded, and separate per person, Workspace, connection and issue."""

import pytest

from app.services.code_intelligence import github_issue_cache as module
from app.services.code_intelligence.github_issue_cache import IssueCache, Scope
from tests.services.code_intelligence.github_issue_support import EVIDENCE, TARGET

SCOPE = Scope("user", "workspace", "connection")


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(module, "monotonic", lambda: now[0])
    return now


def test_an_answer_expires(clock):
    cache = IssueCache()
    cache.remember(SCOPE, TARGET, EVIDENCE)
    assert cache.lookup(SCOPE, TARGET).evidence == EVIDENCE
    clock[0] += module.ANSWER_SECONDS
    assert cache.lookup(SCOPE, TARGET) is None
    assert cache._answers == {}  # The text does not stay in memory.


def test_an_answer_without_evidence_is_told_apart_from_no_answer(clock):
    cache = IssueCache()
    cache.remember(SCOPE, TARGET, None)
    assert cache.lookup(SCOPE, TARGET).evidence is None
    assert cache.lookup(SCOPE, ("acme", "api", 8)) is None


@pytest.mark.parametrize("field", Scope._fields)
def test_no_part_of_the_scope_is_shared(clock, field):
    cache = IssueCache()
    cache.remember(SCOPE, TARGET, EVIDENCE)
    cache.pause(SCOPE, 60)
    other = SCOPE._replace(**{field: "other"})
    assert cache.lookup(other, TARGET) is None
    assert not cache.is_paused(other)


def test_the_oldest_answers_leave_first(clock, monkeypatch):
    monkeypatch.setattr(module, "MAX_ENTRIES", 2)
    cache = IssueCache()
    targets = [("acme", "api", number) for number in (1, 2, 3)]
    for target in targets:
        cache.remember(SCOPE, target, EVIDENCE)
    assert [cache.lookup(SCOPE, target) is not None for target in targets] == [False, True, True]


def test_the_kept_text_is_bounded(clock, monkeypatch):
    monkeypatch.setattr(module, "MAX_CHARS", 10)
    cache = IssueCache()
    cache.remember(SCOPE, ("acme", "api", 1), {"title": "123456"})
    cache.remember(SCOPE, ("acme", "api", 2), {"title": "123456"})
    assert cache.lookup(SCOPE, ("acme", "api", 1)) is None
    assert cache.lookup(SCOPE, ("acme", "api", 2)) is not None
    cache.remember(SCOPE, ("acme", "api", 3), {"title": "12345678901"})
    assert cache._answers == {}


def test_a_pause_ends_and_pauses_are_bounded(clock, monkeypatch):
    monkeypatch.setattr(module, "MAX_ENTRIES", 2)
    cache = IssueCache()
    scopes = [SCOPE._replace(connection_id=str(number)) for number in range(3)]
    for scope in scopes:
        cache.pause(scope, 60)
    assert [cache.is_paused(scope) for scope in scopes] == [False, True, True]
    clock[0] += 60
    assert not any(cache.is_paused(scope) for scope in scopes)


def test_the_text_is_not_in_the_representation(clock):
    cache = IssueCache()
    cache.remember(SCOPE, TARGET, EVIDENCE)
    assert "Stale cache" not in repr(cache.lookup(SCOPE, TARGET))
