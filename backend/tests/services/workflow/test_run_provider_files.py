"""Core run steps load a provider's own files only when it is installed, and refuse clearly without it."""

from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.workflow_runs.documentation import failure_routes
from app.services.workflow_runs.documentation.confluence_v2_errors import V2Error
from app.services.workflow_runs.documentation.publication_failures import class_of_v2_error
from app.services.workflow_runs.platform import availability, bitbucket_cloud, dispatch, pr_reviewers
from tests.fresh_interpreter_support import run_python_probe

_BACKEND = Path(__file__).resolve().parents[3]
_PROBE = """
import asyncio, json, sys
from types import SimpleNamespace
import app.connector_registry as registry
registry._candidates = lambda: iter(())
registry.providers.cache_clear()
import app.main
from app.services.workflow_runs import platform_actions, repository_root
from app.services.workflow_runs.documentation import auto_pages, knowledge, publication_card, s1_graph, write_intent
from app.services.workflow_runs.platform import pr_adoption, pr_reviewers, repo_ref

async def main():
    run = SimpleNamespace(id="r", project_id="p", context={}, node_state={}, current_node_id="n")
    steps = {}
    for key in s1_graph.S1_ACTION_ROUTES:
        outcome, route = await platform_actions.typed_action(None, run, key, {}, None)
        steps[key] = [outcome.ok, outcome.failure_class, route]
    card = await publication_card.publication_payload(None, run)
    return {"steps": steps, "card": card, "context": run.context}

found = asyncio.run(main())
found["loaded"] = sorted(name for name in sys.modules if name.startswith("app.")
                         and any(word in name for word in ("confluence", "bitbucket_cloud", "publication_v2",
                                                           "publication_target", "auto_page_write")))
print("PROBE" + json.dumps(found))
"""


def test_without_providers_documentation_steps_refuse_and_load_no_provider_file(tmp_path):
    done = run_python_probe(_PROBE, cwd=_BACKEND, env={
        **os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path}/none.db"})
    assert done.returncode == 0, done.stderr[-3000:]
    line = next(row for row in done.stdout.splitlines() if row.startswith("PROBE"))
    found = json.loads(line.removeprefix("PROBE"))
    assert found["loaded"] == []
    assert found["steps"] and all(step == [False, "not_configured", "failed"] for step in found["steps"].values())
    assert found["card"]["subject"] == "publication" and "not installed" in found["card"]["missing"]
    assert found["context"] == {}, "a refused step records nothing"


@pytest.mark.asyncio
async def test_reviewers_of_a_repository_without_its_provider_reach_no_provider_file(monkeypatch):
    async def refuse(*_args, **_kwargs):
        raise AssertionError("an absent provider was reached")

    async def linked(_db, _user_id, _platform):
        return "jdoe"

    monkeypatch.setattr(availability, "providers", dict)
    monkeypatch.setattr(bitbucket_cloud, "is_cloud_repository", refuse)
    monkeypatch.setattr(pr_reviewers, "linked_identifier", linked)
    run = SimpleNamespace(requested_by="u", project_id="p")
    ref = SimpleNamespace(provider="bitbucket", args=dict)
    identity, _platform, unresolved = await pr_reviewers.requester_reviewer(None, run, ref)
    assert (identity, unresolved) == ("jdoe", "")


@pytest.mark.parametrize(("kind", "before", "after"), [
    ("conflict", failure_routes.PAGE_CHANGED, failure_routes.PAGE_CHANGED),
    ("permission", dispatch.CLASS_PERMISSION, dispatch.CLASS_PERMISSION),
    ("not_found", failure_routes.TARGET_DRIFT, failure_routes.TARGET_DRIFT),
    ("rejected", dispatch.CLASS_EXTERNAL, dispatch.CLASS_EXTERNAL),
    ("unavailable", failure_routes.PROVIDER_UNAVAILABLE, failure_routes.PUBLISH_UNVERIFIED),
    ("transport", failure_routes.PROVIDER_UNAVAILABLE, failure_routes.PUBLISH_UNVERIFIED),
    ("malformed", failure_routes.TARGET_DRIFT, failure_routes.PUBLISH_UNVERIFIED),
])
def test_a_provider_error_keeps_its_failure_class(kind, before, after):
    error = V2Error(kind, "refused")
    assert class_of_v2_error(error, before_send=True) == before
    assert class_of_v2_error(error, before_send=False) == after
