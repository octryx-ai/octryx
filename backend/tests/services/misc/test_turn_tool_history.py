"""The public contract of a turn's tool history and of a planned tool call."""

import json

from app.services.turn_tool_history import TurnToolHistory, planned_tool_calls

_ENTRIES = [
    None,
    "not a record",
    {"tool_name": " search ", "result": {"hits": 1}},
    {"tool_name": "search", "result": {"error": "HTTP 503"}},
    {"tool_name": "search", "result": {"preview": {"compact_result": {"hits": 2}}}},
    {"tool_name": "broken", "result": {"error": "refused"}},
]


def test_only_successful_results_of_the_tool_are_read_and_compacted():
    history = TurnToolHistory(_ENTRIES)
    assert len(history) == 4
    assert history.successful_results("search") == [{"hits": 1}, {"hits": 2}]
    assert history.latest_successful_result("search") == {"hits": 2}
    assert history.latest_successful_result("broken") == {}
    assert TurnToolHistory(None).successful_results("search") == []


def test_a_failed_call_still_counts_as_attempted():
    history = TurnToolHistory(_ENTRIES)
    assert history.attempted({"broken"}) and history.attempted({" search "})
    assert not history.attempted({"other"}) and not history.attempted({"", " "})


def test_a_call_is_planned_only_for_an_allowed_tool():
    assert planned_tool_calls("search", {}, {"other"}) == []
    for allowed in (None, set(), {"search"}):
        (call,) = planned_tool_calls("search", {"query": "ü"}, allowed)
        assert call["function"]["name"] == "search" and json.loads(call["function"]["arguments"]) == {"query": "ü"}
