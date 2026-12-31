"""Evidence chains, explicit days and conservative validity of decision evidence."""

from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services.content_fencing.knowledge import fence_knowledge_result
from app.services.knowledge.ledger.errors import EvidenceRecordNotFoundError
from app.services.knowledge.retrieval import decision_context as module
from app.services.knowledge.retrieval import decision_followup as follow
from app.services.knowledge.temporal.decision_evidence import decision_context

OBSERVED = date(2025, 6, 1)
DECIDED = ("a:1", "### Note 2024-01-10\nWe decided to use the queue")
WITHDRAWN = ("a:2", "### Note 2024-05-10\nThe decision was withdrawn")


def assess(*passages, as_of=None, observed_on=OBSERVED):
    return decision_context(passages, as_of=as_of, observed_on=observed_on)["assessment"]


def test_before_and_after_a_withdrawal():
    before = decision_context([DECIDED, WITHDRAWN], as_of=date(2024, 3, 1), observed_on=OBSERVED)
    after = decision_context([DECIDED, WITHDRAWN], as_of=date(2024, 6, 1), observed_on=OBSERVED)
    assert before["assessment"]["validity_state"] == "unresolved"
    assert before["chronology"]["histories"][0]["latest_report_key"] == "a:1"
    assert before["chronology"]["histories"][0]["withdrawal_key"] is None
    assert after["assessment"]["validity_state"] == "withdrawal_reported"
    assert after["chronology"]["histories"][0]["withdrawal_key"] == "a:2"
    assert after["as_of"] == "2024-06-01" and after["observed_on"] == "2025-06-01"


def test_observation_day_bounds_what_was_known_without_a_reference_day():
    assert assess(DECIDED, WITHDRAWN, observed_on=date(2024, 3, 1))["validity_state"] == "unresolved"
    assert assess(DECIDED, WITHDRAWN)["validity_state"] == "withdrawal_reported"


def test_same_days_and_passages_repeat_exactly():
    runs = [decision_context([DECIDED, WITHDRAWN], as_of=date(2024, 6, 1), observed_on=OBSERVED) for _ in range(2)]
    assert runs[0] == runs[1]


def test_later_open_question_does_not_hide_the_withdrawal():
    context = decision_context(
        [DECIDED, WITHDRAWN, ("a:3", "### Note 2024-05-20\nCleanup still needs review")], observed_on=OBSERVED,
    )
    group, = context["chronology"]["histories"]
    assert group["qualification_key"] == "a:3" and group["withdrawal_key"] == "a:2"
    assert "a:2" in [e["evidence_key"] for e in group["events"]]
    assert context["assessment"]["validity_state"] == "withdrawal_reported"


@pytest.mark.parametrize(("passages", "state", "reason"), [
    ([("a:1", "We decided to use the queue")], "undated", None),
    ([DECIDED, ("a:2", "The decision was withdrawn")], "unresolved", "undated_withdrawal"),
    ([DECIDED, ("a:2", "### Note 2024-01-10\nThe decision was withdrawn")],
     "contradictory", "report_and_withdrawal_on_same_day"),
    ([DECIDED, ("a:2", "### Note 2024-09-01\nDecision withdrawn, effective from 2024-02-01")],
     "contradictory", "retroactive_withdrawal"),
    ([("a:1", "We decided to use X, valid from 2024-05-01, valid through 2024-02-01")],
     "contradictory", "inconsistent_dates"),
    ([("a:1", "### Note 2024-01-10\nWe decided to use X, valid through 2024-02-01")], "stated_interval_ended", None),
    ([("a:1", "### Note 2024-09-10\nWe decided to use X")], "no_evidence_for_day", None),
    ([DECIDED, ("a:2", "### Note 2024-02-01\nReplaced by Y, valid until 2024-12-31")],
     "unresolved", "withdrawal_announced"),
    ([("a:1", "Because of limited memory")], "not_documented", None),
])
def test_undated_and_contradictory_statements_have_their_own_states(passages, state, reason):
    result = assess(*passages, as_of=date(2024, 6, 1))
    assert result["validity_state"] == state
    if reason:
        assert reason in result["reasons"]


@pytest.mark.parametrize(("text", "state"), [
    ("We decided to use X", "undated"),
    ("### Note 2024-01-01\nWe decided to use X", "recorded"),
    ("We decided to use X, valid from 2024-01-01", "effective_only"),
    ("We decided to use X, valid from 2024-02-30", "invalid"),
    ("We decided to use X, valid from 2024-01-01, changed effective from 2024-03-01", "contradictory"),
])
def test_every_statement_names_its_date_state(text, state):
    assert decision_context([("a:1", text)], observed_on=OBSERVED)["signals"][0]["date_state"] == state


def test_completed_work_does_not_prove_an_effect():
    text = "### Note 2024-01-10\nReduced the timeout to 5. The change was deployed"
    links = assess(("a:1", text))["chains"][0]["links"]
    assert links["implementation"] == {"state": "dated", "evidence_keys": ["a:1"]}
    assert links["effect"] == {"state": "not_found"}
    assert links["decision"] == links["rationale"] == {"state": "not_found"}


def test_chain_links_keep_their_own_evidence():
    links = assess(
        ("a:1", "### Note 2024-01-10\nWe decided to use the queue"),
        ("a:2", "Because the writer was too slow"),
        ("a:3", "### Note 2024-02-10\nThe queue was deployed"),
        ("a:4", "### Note 2024-03-10\nAfter the rollout the error rate dropped"),
        ("a:5", "### Note 2024-04-10\nThere was no measurable effect on latency"),
    )["chains"][0]["links"]
    assert {name: link["evidence_keys"] for name, link in links.items()} == {
        "decision": ["a:1"], "rationale": ["a:2"], "implementation": ["a:3"], "effect": ["a:4"],
        "counter_evidence": ["a:5"],
    }
    assert links["rationale"]["state"] == "undated"


@pytest.mark.parametrize(("text", "withdrawn"), [
    ("Replaced by the current comment: see details", False),
    ("Replaced by the current comment: the decision was withdrawn", True),
    ("Durch den aktuellen Kommentar ersetzt", False),
    ("The decision was not withdrawn", False),
    ("The decision will be withdrawn", False),
    ("The decision cannot be revoked", False),
    ("Withdrawn because it was not implemented", True),
    ("Die Regel ist nicht mehr gültig und ersetzt durch Y", True),
    ("Der Beschluss wurde widerrufen", True),
])
def test_only_asserted_withdrawals_count(text, withdrawn):
    result = assess(DECIDED, ("a:2", f"### Note 2024-05-10\n{text}"))
    assert (result["validity_state"] == "withdrawal_reported") is withdrawn


def test_withdrawal_in_another_source_is_a_lead_not_proof():
    result = assess(DECIDED, ("b:1", "### Note 2024-05-10\nThe decision was withdrawn"))
    assert result["validity_state"] == "possible_withdrawal"
    assert result["possible_withdrawal_keys"] == ["b:1"]
    older = assess(DECIDED, ("b:1", "### Note 2023-05-10\nThe decision was withdrawn"))
    assert older["validity_state"] == "unresolved" and not older["possible_withdrawal_keys"]


def test_assessment_metadata_stays_outside_the_fence():
    context = decision_context([DECIDED, WITHDRAWN], observed_on=OBSERVED)
    fenced = fence_knowledge_result("knowledge_search", {"decision_context": context})["decision_context"]
    assert fenced["assessment"] == context["assessment"]
    assert "<<<" in fenced["signals"][0]["excerpt"]


def _hit(key, text, title="REF-1: Queue"):
    evidence = SimpleNamespace(evidence_key=key, revision_id=key.partition(":")[0], text=text, source_title=title)
    return SimpleNamespace(workspace_id="local", hit=SimpleNamespace(evidence=evidence))


RESULT = SimpleNamespace(evidence=[
    _hit(*DECIDED), _hit("b:1", "Setting = 1"), _hit("c:1", "Setting = 2"), _hit("d:1", "Setting = 3"),
    _hit("e:4", "### Note 2024-05-10\nThe decision was withdrawn", title="Archive"),
])


@pytest.mark.parametrize(("as_of", "state"), [
    (date(2024, 3, 1), "unresolved"), (date(2024, 6, 1), "possible_withdrawal"),
])
async def test_retitled_withdrawal_beyond_the_leading_revisions_is_found(monkeypatch, as_of, state):
    read = AsyncMock(return_value=("local", SimpleNamespace(current=True, passages=[])))
    monkeypatch.setattr(module, "scoped_read", read)
    context = await module.search_decisions(None, None, RESULT, as_of, observed_on=OBSERVED)
    assert [c.kwargs["evidence_key"] for c in read.await_args_list] == ["a:1", "b:1", "c:1", "e:4"]
    assert context["assessment"]["validity_state"] == state
    assert (context["review"]["read_first"][0] == "e:4") is (state == "possible_withdrawal")
    coverage = context["coverage"]
    assert not coverage["complete"] and (coverage["revisions_found"], coverage["revisions_read"]) == (5, 4)
    assert {"revisions_not_read", "follow_up_not_run"} <= set(coverage["limits"])


@pytest.mark.parametrize("as_of", [date(2024, 3, 1), date(2024, 6, 1)])
async def test_current_read_access_applies_to_every_day(monkeypatch, as_of):
    async def read(db, *, scope, evidence_key, window):
        if evidence_key == "e:4":
            raise EvidenceRecordNotFoundError()
        return "local", SimpleNamespace(current=True, passages=[])

    monkeypatch.setattr(module, "scoped_read", read)
    context = await module.search_decisions(None, None, RESULT, as_of, observed_on=OBSERVED)
    assert "e:4" not in str(context)
    assert context["assessment"]["validity_state"] == "unresolved"
    assert "revisions_not_read" in context["coverage"]["limits"]
    monkeypatch.setattr(module, "scoped_read", AsyncMock(side_effect=EvidenceRecordNotFoundError()))
    assert await module.search_decisions(None, None, RESULT, as_of, observed_on=OBSERVED) is None


async def _follow(monkeypatch, *, title, text, stale=False):
    passages = {"a:1": "### Note 2024-01-10\nWe decided to use encryption", "a:2": "Encryption protects files"}
    titles = dict.fromkeys(passages, ("home", "REF-1: API gateway"))
    context = decision_context(passages.items(), observed_on=OBSERVED)
    hit = SimpleNamespace(evidence_key="z:1", source_title=title, text=text)
    monkeypatch.setattr(follow, "retrieve_workspace_evidence", AsyncMock(return_value=SimpleNamespace(evidence=[hit])))
    read = SimpleNamespace(current=not stale, passages=[("z:1", text)])
    monkeypatch.setattr(follow, "scoped_read", AsyncMock(return_value=("home", read)))
    limits, keys = await follow.later_evidence(
        None, scope=SimpleNamespace(primary=SimpleNamespace(project_id="home")), runtime=None, products=None,
        version=None, context=context, passages=passages, titles=titles, as_of=None, observed_on=OBSERVED,
    )
    return context["chronology"]["histories"][0], limits, keys


async def test_follow_up_matches_the_subject_in_the_text_when_the_title_changed(monkeypatch):
    text = "### Note 2024-05-10\nAPI encryption: the decision was withdrawn"
    group, _, keys = await _follow(monkeypatch, title="Archive", text=text)
    assert keys == ["z:1"] and group["compare_in_order"] == ["a:1", "z:1"]


async def test_follow_up_reports_undated_unverified_and_unconfirmed_withdrawals(monkeypatch):
    undated = "API encryption: the decision was withdrawn"
    group, _, keys = await _follow(monkeypatch, title="Archive", text=undated)
    assert keys == ["z:1"] and group["follow_up"] == "undated_withdrawal_found"
    _, limits, keys = await _follow(monkeypatch, title="Archive", text=undated, stale=True)
    assert "follow_up_unverified" in limits and not keys
    _, limits, keys = await _follow(monkeypatch, title="Archive", text="The decision was withdrawn")
    assert "withdrawal_with_unconfirmed_subject" in limits and not keys
