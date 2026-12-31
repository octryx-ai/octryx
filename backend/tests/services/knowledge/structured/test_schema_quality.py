"""Observed hierarchies expose their contradictions, and missing relation rules are an explicit state."""

from collections import Counter

from octryx_knowledge.schema import SchemaRules

from app.services.knowledge.structured.schema_summary import MAX_VALUES, ontology, taxonomy

GROUP = ("records", "Item")


def _classes(*pairs):
    return {GROUP: {str(n): {"subcategory": child, "category": parent} for n, (child, parent) in enumerate(pairs)}}


def _cyclic(result):
    return {(row["child"], row["parent"]) for row in result["pairs"] if row["cyclic"]}


def test_opposite_observations_are_a_conflict_but_neighbours_are_not():
    result = taxonomy(_classes(("B", "A"), ("a", "b"), ("Leaf", "A")), SchemaRules())
    assert _cyclic(result) == {("B", "A"), ("a", "b")}
    assert result["cyclic_count"] == 2
    assert {row["status"] for row in result["pairs"]} == {"suggested"}


def test_an_ordinary_hierarchy_has_no_conflict():
    result = taxonomy(_classes(("Port", "Network"), ("Port", "Shipping"), ("Network", "Root")), SchemaRules())
    assert _cyclic(result) == set() and result["cyclic_count"] == 0


def test_an_observation_against_an_approved_rule_is_marked_without_changing_the_rule():
    rules = SchemaRules(broader=(("Port", "Network"),))
    [row] = taxonomy(_classes(("Network", "Port")), rules)["pairs"]
    assert row["cyclic"] and row["status"] == "suggested"
    assert rules.broader == (("Port", "Network"),)


def test_a_conflict_outside_the_shown_pairs_is_still_counted():
    common = [(f"child {n}", "Parent") for n in range(MAX_VALUES)] * 2
    result = taxonomy(_classes(*common, ("X", "Y"), ("Y", "X")), SchemaRules())
    assert result["truncated"] and not _cyclic(result)
    assert result["cyclic_count"] == 2


def test_missing_relation_rules_differ_from_satisfied_rules():
    counts = Counter({("A", "uses", "B"): 2})
    missing = ontology({}, counts, SchemaRules(broader=(("A", "B"),)), "v1")
    checked = ontology({}, counts, SchemaRules(relations=(("A", "uses", "B"),)), "v1")
    assert missing["relation_rules"] == {"state": "not_configured", "count": 0}
    assert missing["checks"][0]["status"] == "unconstrained"
    assert checked["relation_rules"] == {"state": "configured", "count": 1}
    assert checked["checks"][0]["status"] == "allowed"
