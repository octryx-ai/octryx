"""Enabled catalog integrations decide in a real workflow review; one that cannot run blocks instead of being skipped."""

from __future__ import annotations

import pytest
from octryx_plugins.integrations import IntegrationManifest

from app.models import User
from app.services.integration_catalog import registry, store
from app.services.integration_catalog.registry import IntegrationProvider
from app.services.integration_catalog.review import with_integrations
from app.services.workflow_runs.review.checks import ReviewChecks
from tests.agent_definition_revision_fixtures import make_project
from tests.pr_review_bot_flow_support import _git
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.services.workflow.test_review_sdk_checks import RoundCheck, _due, _host, _reviewed

pytestmark = pytest.mark.usefixtures("scripted_pool")
CONFLICTS, WHITESPACE = "octryx.conflict-markers", "octryx.trailing-whitespace"
CONFLICT = "<" * 7 + " ours\na = 1\n" + "=" * 7 + "\na = 2\n" + ">" * 7 + " theirs\n"


async def _enable(db, run, key, *, workspace_id=None, manifest=None, **changes):
    manifest = manifest or registry.catalog().get(key)
    actor = await db.get(User, run.requested_by)
    values = {"enabled": True, "manifest_digest": manifest.digest, "version": manifest.version,
              "capabilities": list(manifest.capabilities),
              "settings": manifest.configure({}), "permissions": list(manifest.permissions), **changes}
    await store.save(db, workspace_id or run.project_id, key, expected_revision=0, actor_id=actor.id, **values)
    await db.commit()


def _pause(run):
    assert (run.status, run.pause_reason) == ("paused", "review_no_decision") and "review" not in run.context
    return run.node_state["pause"]["message"]


async def test_an_enabled_integration_turns_the_reviewers_pass_into_changes(db, tmp_path):
    run, _session, root = await _due(db, tmp_path)
    (root / "merge.py").write_text(CONFLICT)
    await _enable(db, run, CONFLICTS)
    await _reviewed(db, run, with_integrations(None))
    review = run.context["review"]
    (finding,) = review["findings"]
    assert (review["verdict"], finding["severity"], finding["file"], finding["line"]) == (
        "changes", "high", "merge.py", 1)
    assert (review["review_checks"]["status"], review["review_checks"]["checked"]) == ("changes", [CONFLICTS])
    assert (run.status, run.current_node_id) == ("running", "work")


async def test_trailing_whitespace_is_a_note_that_does_not_stop_the_run(db, tmp_path):
    run, _session, root = await _due(db, tmp_path)
    (root / "notes.py").write_text("a = 1 \n")
    await _enable(db, run, CONFLICTS)
    await _enable(db, run, WHITESPACE)
    await _reviewed(db, run, with_integrations(None))
    review = run.context["review"]
    assert (run.status, review["verdict"], [item["severity"] for item in review["findings"]]) == (
        "completed", "pass", ["low"])
    assert review["review_checks"]["checked"] == [CONFLICTS, WHITESPACE]


async def test_the_stored_settings_reach_the_check(db, tmp_path):
    run, _session, root = await _due(db, tmp_path)
    (root / "tests").mkdir()
    (root / "tests" / "merge.txt").write_text(CONFLICT)
    await _enable(db, run, CONFLICTS, settings={"enabled_in_tests": False})
    await _reviewed(db, run, with_integrations(None))
    assert (run.status, run.context["review"]["findings"]) == ("completed", [])
    assert run.context["review"]["review_checks"]["status"] == "pass"


@pytest.mark.parametrize("setup", ["nothing", "disabled", "other_workspace"])
async def test_a_workspace_without_an_enabled_integration_keeps_the_model_only_review(db, tmp_path, setup):
    run, _session, root = await _due(db, tmp_path)
    (root / "merge.py").write_text(CONFLICT)
    if setup == "disabled":
        await _enable(db, run, CONFLICTS, enabled=False, permissions=[], manifest_digest="0" * 64)
    elif setup == "other_workspace":
        other = await make_project(db)
        await _enable(db, run, CONFLICTS, workspace_id=other.id, manifest_digest="0" * 64)
    await _reviewed(db, run, with_integrations(None))
    assert (run.status, run.context["review"]["verdict"]) == ("completed", "pass")
    assert "review_checks" not in run.context["review"]


@pytest.mark.parametrize(("changes", "reason"), [
    ({"manifest_digest": "0" * 64}, "not the one that was approved"),
    ({"version": "0.9.0"}, "not the one that was approved"),
    ({"permissions": []}, "not the one that was approved"),
    ({"permissions": ["review.diff.read", "review.write"]}, "not the one that was approved"),
    ({"settings": {"enabled_in_tests": "yes"}}, "settings are not valid"),
    ({"settings": {"unknown": True}}, "settings are not valid"),
])
async def test_an_enabled_integration_that_no_longer_matches_blocks_the_review(db, tmp_path, changes, reason):
    run, _session, _root = await _due(db, tmp_path)
    await _enable(db, run, CONFLICTS, **changes)
    await _enable(db, run, WHITESPACE)
    await _reviewed(db, run, with_integrations(None))
    message = _pause(run)
    assert "review_checks_incomplete" in message and CONFLICTS in message and reason in message
    assert run.node_state["pause"]["review_checks"]["checked"] == [WHITESPACE]


def _provider(factory):
    manifest = IntegrationManifest("example.limits", "Limits", "1.0.0", ("review.check",), ("review.diff.read",))
    return IntegrationProvider(manifest, factory)


def _unreachable(settings):
    raise OSError("private detail")


@pytest.mark.parametrize(("installed", "reason"), [(False, "not installed"), (True, "not available")])
async def test_a_missing_or_failing_integration_blocks_the_review(db, tmp_path, installed, reason):
    run, _session, _root = await _due(db, tmp_path)
    provider = _provider(_unreachable)
    await _enable(db, run, "example.limits", manifest=provider.manifest)
    registry.install_integrations([provider] if installed else ())
    try:
        await _reviewed(db, run, with_integrations(None))
    finally:
        registry.install_integrations(())
    message = _pause(run)
    assert "example.limits" in message and reason in message and "private detail" not in message


async def test_the_hosts_checks_and_the_catalog_decide_together(db, tmp_path):
    run, _session, root = await _due(db, tmp_path)
    (root / "merge.py").write_text(CONFLICT)
    await _enable(db, run, CONFLICTS)
    host = _host(RoundCheck(), required=("no-round",))
    await _reviewed(db, run, with_integrations(host))
    review = run.context["review"]
    assert review["review_checks"]["checked"] == ["no-round", CONFLICTS]
    assert sorted(item["file"] for item in review["findings"]) == ["merge.py", "totals.py"]


@pytest.mark.parametrize(("host", "reason"), [
    (_host(required=("no-round",)), "required check is missing"),
    (_host(expected_revision="0" * 40), "revision is stale"),
])
async def test_the_catalog_does_not_replace_what_the_host_requires(db, tmp_path, host, reason):
    run, _session, _root = await _due(db, tmp_path)
    await _enable(db, run, CONFLICTS)
    await _reviewed(db, run, with_integrations(host))
    assert reason in _pause(run)


async def test_a_failing_host_is_not_covered_up_by_the_catalog(db, tmp_path):
    run, _session, _root = await _due(db, tmp_path)
    await _enable(db, run, CONFLICTS)

    async def broken(db, run):
        raise RuntimeError("no configuration")

    await _reviewed(db, run, with_integrations(broken))
    assert "could not be loaded" in _pause(run)


@pytest.mark.parametrize("narrow", [True, False])
async def test_a_host_cannot_hide_a_part_of_the_change_from_the_catalog(db, tmp_path, narrow):
    run, _session, root = await _due(db, tmp_path)
    base = _git(root, "rev-parse", "HEAD")
    (root / "merge.py").write_text(CONFLICT)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "merge")
    (root / "later.py").write_text("a = 1\n")
    run.context = {**dict(run.context or {}), "base_sha": base}
    await db.commit()
    await _enable(db, run, CONFLICTS)
    head = _git(root, "rev-parse", "HEAD")

    async def host(db, run):
        return ReviewChecks((RoundCheck(severity="low"),), ("no-round",), base_revision=head if narrow else base)

    await _reviewed(db, run, with_integrations(host))
    if narrow:
        assert "whole change" in _pause(run)
    else:
        assert "merge.py" in [item["file"] for item in run.context["review"]["findings"]]
