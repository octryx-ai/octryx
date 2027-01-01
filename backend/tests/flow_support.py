"""Stand-ins for flow tests: a synthetic source on the source contract and the gateway model behind Compose. The real
dispatch admission runs; only the Workspace's model decision and the provider driver are stand-ins."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.services.workflow_runs.sources.contract import register_source, unregister_source

SOURCE = "synthetic_tickets"
TICKETS = [
    {"id": "OPS-1", "title": "Checkout copy reviewed", "kind": "issue", "status": "Done", "assignee": "Ann",
     "updated_at": "2026-11-27T16:00:00Z", "link": "https://jira.example.test/browse/OPS-1",
     "raw": {"fields": {"priority": "Medium"}}},
    {"id": "OPS-2", "title": "Login is slow", "kind": "issue", "status": "Blocked", "assignee": "Ben",
     "customer": "Acme", "created_at": "2026-11-26T09:00:00Z"},
]
BRIEF = "Yesterday: OPS-1 done (Ann). Today: OPS-2 (Ben). Blockers: OPS-2 is blocked for Acme."


async def connect(db, workspace_id: str, key: str = SOURCE, settings: dict | None = None) -> None:
    from app.models import Project

    project = await db.get(Project, workspace_id)
    flows = dict(dict(project.config or {}).get("flows") or {})
    project.config = {**dict(project.config or {}),
                      "flows": {**flows, "sources": {**dict(flows.get("sources") or {}), key: settings or {}}}}
    await db.flush()


@pytest.fixture
def tickets():
    seen = []

    async def adapter(_db, request):
        seen.append(request)
        return {"items": TICKETS, "next_cursor": None}

    register_source(SOURCE, adapter)
    yield seen
    unregister_source(SOURCE)


@pytest.fixture
def gateway_model(monkeypatch):
    import app.agent.providers as providers
    from app.services.model_gateway import dispatch_admission
    from app.services.workspace_composition import runtime_choice

    state = SimpleNamespace(answer={"brief": BRIEF, "cited": ["OPS-1", "OPS-2"]}, calls=[], decided=[])

    async def runtimes(_db, _project_id, **_kwargs):
        return [{"model": "company-default", "provider_name": "test", "driver": "litellm_gateway",
                 "use_case_tags": []}]

    async def workspace_admission(_db, *, project_ids, owner, authorized_project_ids=None):
        def decide(alias):
            state.decided.append((owner, alias, project_ids))
            return SimpleNamespace(allowed=True, alias=alias, reason="")

        return SimpleNamespace(decide=decide, driver_admission=None, evidence=lambda **_kwargs: {})

    class Client:
        def __init__(self, **_runtime):
            pass

        async def chat(self, *, messages, model, **kwargs):
            state.calls.append({"messages": messages, "model": model, **kwargs})
            return {"content": json.dumps(state.answer), "usage": {"prompt_tokens": 900, "completion_tokens": 120}}

    monkeypatch.setattr(runtime_choice, "configured_runtimes", runtimes)
    monkeypatch.setattr(dispatch_admission, "resolve_workspace_admission", workspace_admission)
    monkeypatch.setattr(providers, "get_provider", lambda **runtime: Client(**runtime))
    return state
