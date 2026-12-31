"""Run links and raw intake fields must belong to the installed source."""

from types import SimpleNamespace

from app import connector_registry
from app.services.secure_work.automation_eligibility import work_item_automation_eligibility
from app.services.workflow_runs.records import ticket_key_of


def _item(source):
    return SimpleNamespace(source_type=source, source_key="PROJ-1", labels_json=["octryx"], sync_state="active",
                           work_state="intake", description="Example",
                           source_fields_json={"raw": {"fields": {"acceptanceCriteria": "One requirement"}}})


def test_raw_acceptance_is_only_interpreted_by_its_own_provider():
    for kind, missing in [("jira", False), ("platform", True), ("unknown", True)]:
        item = _item(kind)
        reasons = work_item_automation_eligibility(item)["review_reasons"]
        assert ("missing_acceptance_criteria" in reasons) is missing
        item.source_fields_json["acceptance_criteria"] = "A shared requirement"
        assert "missing_acceptance_criteria" not in work_item_automation_eligibility(item)["review_reasons"]


def test_absent_or_ambiguous_ticket_provider_never_claims_a_key(monkeypatch):
    item = _item("jira")
    assert ticket_key_of(item) == item.source_key
    for keys in ([], ["other"], ["jira", "other"]):
        monkeypatch.setattr(connector_registry, "provider_modules", lambda *args, **kwargs: dict.fromkeys(keys, object()))
        assert ticket_key_of(item) is None


def test_no_raw_fallback_after_removing_the_provider(monkeypatch):
    monkeypatch.setattr(connector_registry, "provider_modules", lambda *args, **kwargs: {})
    assert "missing_acceptance_criteria" in work_item_automation_eligibility(_item("jira"))["review_reasons"]


def test_worker_timestamp_keeps_one_column_and_both_attribute_names():
    from datetime import datetime

    from app.models.worker.worker import WorkerRuntimeState

    moment = datetime(2026, 1, 1)
    row = WorkerRuntimeState(last_jira_scan=moment)
    assert row.last_source_scan == moment
    row.last_source_scan = None
    assert row.last_jira_scan is None
    assert "last_jira_scan" in WorkerRuntimeState.__table__.c
    assert "last_source_scan" not in WorkerRuntimeState.__table__.c


def test_ambiguous_documentation_adapter_never_runs(monkeypatch):
    import pytest

    from app.services.workflow_runs.documentation import page, target

    assert target.provider_installed()
    monkeypatch.setattr(target, "provider_modules", lambda **_: {target.PROVIDER: object(), "other": object()})
    assert not target.provider_installed()
    assert page.documentation_settings({page.SETTINGS_KEY: {target.SPACE_SETTING: "DOCS"}}) is None
    with pytest.raises(target.ConnectionUnavailableError):
        target.adapter()


def test_receipt_names_are_independent_of_provider_installation(monkeypatch):
    from app.services.workflow_runs.platform import external_writes, story_writes

    monkeypatch.setattr(connector_registry, "provider_modules", lambda *args, **kwargs: {})
    assert external_writes.TICKET_SLOT == "jira.issue:ticket"
    assert external_writes.FOLLOW_UP_SLOT == "jira.issue:follow_up"
    assert external_writes.link_slot("REF-1") == "jira.link:REF-1"
    assert external_writes.ROUND_PREFIX == "jira.round_comment:"
    assert external_writes.COMMENT_PREFIX == "jira.comment:"
    assert story_writes.story_slot("REF-1", "a").startswith("jira.issue:story:")


def test_tracker_transport_requires_an_exact_classified_polling_provider(monkeypatch):
    import pytest

    from app.services.secure_work.intake import connection_access as access

    monkeypatch.setattr(access, "egress_transport", lambda _: pytest.fail("unexpected transport"))
    for kind, key, poll in [("jira", "other", True), ("jira", "jira", False), ("other", "other", True)]:
        specs = {kind: SimpleNamespace(key=key, poll=poll)}
        monkeypatch.setattr(access, "providers", lambda: specs)
        with pytest.raises(ValueError):
            access.ConnectionAccess(kind, "", {}, {}, None)._transport()
