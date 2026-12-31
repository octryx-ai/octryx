"""Public contracts between the connector watcher modules: Bitbucket payload parts and rule evaluation."""

from __future__ import annotations

import pytest

from app.models import ConnectorWatcher, ConnectorWatcherEvent, ConnectorWatcherRule
from app.services.connector_watcher_bitbucket import normalize_bitbucket_event
from app.services.connector_watcher_bitbucket_payload import read_bitbucket_event
from app.services.connector_watcher_rule_logic import (
    evaluate_rule_for_payload,
    matching_rules_for_event,
    normalize_rule_definition,
)

ZERO_HASH = "0" * 40


def _push_payload(**overrides) -> dict:
    return {
        "eventKey": "repo:refs_changed",
        "actor": {"displayName": "alice"},
        "repository": {"slug": "shop-api", "project": {"key": "OCX"}},
        "changes": [{"refId": "refs/heads/feature/OCX-7", "type": "UPDATE", "fromHash": "aaa", "toHash": "bbb"}],
        "commits": [{"id": "bbb", "message": "OCX-8 change", "author": {"name": "alice"}}],
        **overrides,
    }


def _rule(**overrides) -> ConnectorWatcherRule:
    values = {
        "connector_name": "jira-cloud",
        "event_types_json": ["jira.issue.updated"],
        "conditions_json": {"all": [{"field": "scope.project", "operator": "equals", "value": "OCX"}]},
        "actions_json": ["notify", "request_approval", "unknown"],
    }
    return ConnectorWatcherRule(**{**values, **overrides})


def test_bitbucket_push_is_normalized_from_its_parts():
    result = normalize_bitbucket_event(_push_payload(), watcher_scope={"team": "a"})

    assert result["event_type"] == "bitbucket.commit.pushed"
    assert result["external_id"] == "commit:bbb:commit.pushed"
    assert result["actor"] == "alice"
    assert result["scope"] == {
        "team": "a",
        "bitbucket_project_key": "OCX",
        "repository_slug": "shop-api",
        "repository_name": "shop-api",
        "branch": "feature/OCX-7",
        "work_item_keys": ["OCX-7", "OCX-8"],
    }
    # Absent parts are left out, a False flag is kept.
    assert result["normalized"] == {
        "bitbucket_action": "commit.pushed",
        "repository": {"project_key": "OCX", "slug": "shop-api", "name": "shop-api"},
        "branch": "feature/OCX-7",
        "commit": {"hash": "bbb", "previous_hash": "aaa", "message": "OCX-8 change", "author": "alice"},
        "commits": [{"hash": "bbb", "message": "OCX-8 change", "author": "alice"}],
        "force_push": False,
        "work_item_keys": ["OCX-7", "OCX-8"],
        "requires_replan": True,
        "human_actor": True,
    }


@pytest.mark.parametrize(
    ("change", "action"),
    [
        ({"refId": "refs/heads/x", "fromHash": ZERO_HASH, "toHash": "b"}, "branch.created"),
        ({"refId": "refs/heads/x", "fromHash": "a", "toHash": ZERO_HASH}, "branch.deleted"),
        ({"refId": "refs/heads/x", "forced": True}, "commit.force_pushed"),
    ],
)
def test_bitbucket_ref_change_decides_the_action(change, action):
    result = normalize_bitbucket_event(_push_payload(changes=[change]), watcher_scope={})
    assert result["event_type"] == f"bitbucket.{action}"


def test_bitbucket_automation_push_needs_no_replan():
    result = normalize_bitbucket_event(_push_payload(actor={"name": "release-bot"}), watcher_scope={})
    assert result["normalized"]["human_actor"] is False
    assert result["normalized"]["requires_replan"] is False


def test_bitbucket_payload_reader_returns_every_part():
    event = read_bitbucket_event(_push_payload(participant={"user": {"name": "bob"}, "status": "APPROVED"}))

    assert event.repository["slug"] == "shop-api"
    assert event.changed_branch == "feature/OCX-7"
    assert event.commit["hash"] == "bbb"
    assert event.reviewer == {"name": "bob", "status": "APPROVED"}
    assert event.actor == "alice"
    assert (event.pull_request, event.build, event.comment) == ({}, {}, {})
    assert read_bitbucket_event({}).changed_branch is None


def test_rule_evaluation_carries_the_whole_outcome():
    payload = {"connector_name": "jira-cloud", "event_type": "jira.issue.updated", "scope": {"project": "OCX"}}

    matched = evaluate_rule_for_payload(_rule(), payload)
    assert matched.matched is True
    assert matched.decision == "request_approval"
    assert [action["type"] for action in matched.actions] == ["notify", "request_approval"]
    assert [result["status"] for result in matched.action_results] == ["decision_recorded"] * 2

    missed = evaluate_rule_for_payload(_rule(), {**payload, "scope": {"project": "OTHER"}})
    assert (missed.matched, missed.decision, missed.actions, missed.action_results) == (False, "not_matched", [], [])
    assert missed.reasons == ["scope.project equals 'OCX': not matched"]


def test_only_matching_rules_are_returned_for_an_event_in_order():
    watcher = ConnectorWatcher(connector_name="jira-cloud", connector_instance="acme", provider_type="jira")
    event = ConnectorWatcherEvent(event_type="jira.issue.updated", scope_json={"project": "OCX"})
    first, other, last = _rule(name="first"), _rule(connector_name="else"), _rule(name="last", actions_json=[])

    found = matching_rules_for_event([first, other, last], watcher=watcher, event=event)

    assert [rule for rule, _ in found] == [first, last]
    assert [evaluation.decision for _, evaluation in found] == ["request_approval", "audit_only"]


def test_rule_definition_is_bounded_and_defaults_to_audit_only():
    definition = normalize_rule_definition(
        {
            "actions": ["unknown"],
            "conditions": {"all": [{"field": "actor", "operator": "EXISTS"}, {"field": "actor", "operator": "regex"}]},
            "priority": 99999,
        }
    )
    assert definition["actions_json"] == [{"type": "audit_only"}]
    assert definition["conditions_json"] == {"all": [{"field": "actor", "operator": "exists", "value": None}]}
    assert definition["priority"] == 10000
    assert (definition["status"], definition["is_active"]) == ("draft", True)
    assert normalize_rule_definition({"priority": "x"})["priority"] == 100
