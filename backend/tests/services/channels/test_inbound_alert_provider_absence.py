"""An alert source, its samples and its target section exist only while their provider is installed."""

from __future__ import annotations

import pytest

from tests.support.provider_install_support import named_providers, probe

_ALERTS = """
from app.services.inbound_alert_format import (
    POLLED_SOURCE_TYPES, RUN_EVENT_SOURCE_TYPES, SOURCE_LABELS, normalize_alert)
from app.services.inbound_alerts.occurrence import OCCURRENCE_SOURCE_TYPES
from app.services.inbound_alerts.samples import samples_for
from app.services.inbound_alerts.signature import DELIVERY_ID_HEADERS, TOKEN_HEADERS
from app.services.inbound_alerts.source_gate import sent_by_installed_provider
from app.services.inbound_alerts.targets import OFFERED_FAMILIES, parse_alert_targets
def refused(source):
    try:
        normalize_alert(source, {})
    except ValueError:
        return True
    return False
target = {"id": "a", "match": {"labels": {"service": "a"}}}
sections = {"kubernetes": {"namespace": "shop"}, "ci": {"jenkins_jobs": ["a"]}, "servicenow": {"cmdb_ci": "a"}}
pull = {"action": "opened", "pull_request": {"number": 1}}
result = {
    "labels": dict(SOURCE_LABELS), "polled": sorted(POLLED_SOURCE_TYPES), "run_events": sorted(RUN_EVENT_SOURCE_TYPES),
    "samples": {key: samples_for(key) for key in SOURCE_LABELS}, "occurrences": sorted(OCCURRENCE_SOURCE_TYPES),
    "headers": [*DELIVERY_ID_HEADERS, *TOKEN_HEADERS], "families": list(OFFERED_FAMILIES),
    "context": [item.as_context() for item in parse_alert_targets([target])[0]],
    "probed": {
        "refused": [source for source in ("alertmanager", "sentry", "jira_change", "nagios") if refused(source)],
        "no_samples": [source for source in ("alertmanager", "sentry") if not samples_for(source)],
        "sections": [key for key, value in sections.items() if parse_alert_targets([{**target, key: value}])[0]],
        "github": sent_by_installed_provider("scm_pull_request", pull, {"X-GitHub-Event": "pull_request"}),
    },
}
"""


def _offers(found: dict) -> dict:
    return {key: value for key, value in found.items() if key != "probed"}


def test_without_providers_only_the_generic_source_is_offered():
    found = probe(_ALERTS)
    assert named_providers(_offers(found)) == set()
    assert found["labels"] == {"generic": "Any JSON"}
    assert found["polled"] == found["occurrences"] == []
    # The two neutral kinds stay known, so a stored webhook of one is never taken for an alert; neither is offered.
    assert found["run_events"] == ["ci_build", "scm_pull_request"]
    assert found["headers"] == ["x-webhook-delivery", "x-delivery-id", "x-request-id", "x-webhook-secret"]
    assert found["families"] == ["logs", "metrics", "ci_deploy", "tickets", "knowledge"]
    assert found["probed"] == {"refused": ["alertmanager", "sentry", "jira_change", "nagios"],
                               "no_samples": ["alertmanager", "sentry"], "sections": [], "github": False}


@pytest.mark.parametrize(("installed", "named", "labels", "probed"), [
    (("prometheus", "kubernetes"), {"alertmanager", "kubernetes"}, {"alertmanager", "generic"},
     {"refused": ["sentry", "jira_change", "nagios"], "no_samples": ["sentry"], "sections": ["kubernetes"],
      "github": False}),
    (("sentry", "jenkins"), {"sentry", "jenkins"}, {"sentry", "ci_build", "generic"},
     {"refused": ["alertmanager", "jira_change", "nagios"], "no_samples": ["alertmanager"], "sections": ["ci"],
      "github": False}),
    (("github",), {"github"}, {"scm_pull_request", "ci_build", "generic"},
     {"refused": ["alertmanager", "sentry", "jira_change", "nagios"], "no_samples": ["alertmanager", "sentry"],
      "sections": [], "github": True}),
])
def test_a_partial_install_offers_its_own_sources_and_no_other(installed, named, labels, probed):
    found = probe(_ALERTS, *installed)
    assert named_providers(_offers(found)) == named
    assert set(found["labels"]) == labels
    assert found["probed"] == probed


def test_the_full_install_keeps_its_sources_in_order():
    found = probe(_ALERTS, full=True)
    assert list(found["labels"]) == ["alertmanager", "grafana", "datadog", "pagerduty", "sentry", "generic",
                                     "jira_change", "servicenow_change", "scm_pull_request", "ci_build"]
    assert found["labels"]["scm_pull_request"] == "Pull request (GitHub, GitLab, Bitbucket)"
    assert found["labels"]["ci_build"] == "CI build (GitHub Actions, GitLab, Bitbucket, Jenkins)"
    assert found["occurrences"] == ["alertmanager", "grafana"]
    assert found["polled"] == ["jira_change", "servicenow_change"]
    assert all(found["samples"].values()) and "kubernetes" in found["families"]
    assert {"x-github-delivery", "x-gitlab-event-uuid", "x-request-uuid", "x-gitlab-token"} <= set(found["headers"])
    assert found["probed"]["sections"] == ["kubernetes", "ci", "servicenow"] and found["probed"]["github"] is True
