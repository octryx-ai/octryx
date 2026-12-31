from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import pytest
from sqlalchemy import select

from app.agent.providers.base import BaseLLMProvider
from app.models import WorkflowRun
from app.services.content_detection import ner
from app.services.content_security import ner_settings
from tests.flow_support import BRIEF, connect, tickets  # noqa: F401 - fixture
from tests.phased_workflow_fixtures import admin_user, publish_phased, run_workspace
from tests.services.invocations.invocation_support import integration_key
from tests.test_nocode_daily_brief_spike import DAILY_BRIEF

NAME = "Ann"


@dataclass
class _Result:
    entity_type: str
    start: int
    end: int


class _Engine:
    def analyze(self, text: str, *, language: str, entities: list[str], score_threshold: float) -> list[_Result]:
        found, at = [], text.find(f"{NAME}\"")
        while at >= 0 and "PERSON" in entities:
            found.append(_Result("PERSON", at, at + len(NAME)))
            at = text.find(f"{NAME}\"", at + 1)
        return found


class _Capturing(BaseLLMProvider):
    name = "test"
    sent: list[Any] = []

    def __init__(self, **_runtime: Any) -> None:
        pass

    async def chat(self, messages: list[dict], model: str, tools: list[dict] | None = None, temperature: float = 0,
                   max_tokens: int = 4096, reasoning_effort: str | None = None) -> dict[str, Any]:
        _Capturing.sent.append(messages)
        return {"content": json.dumps({"brief": BRIEF, "cited": ["OPS-1", "OPS-2"]}),
                "usage": {"prompt_tokens": 900, "completion_tokens": 120}}

    async def list_models(self) -> list[dict]:
        return []

    async def close(self) -> None:
        return None


@pytest.fixture
def platform_model(monkeypatch):
    import app.agent.providers as providers
    from app.services.model_gateway import dispatch_admission
    from app.services.workspace_composition import runtime_choice

    async def runtimes(_db, _project_id, **_kwargs):
        return [{"model": "company-default", "provider_name": "test", "driver": "litellm_gateway",
                 "use_case_tags": []}]

    async def workspace_admission(_db, *, project_ids, owner, authorized_project_ids=None):
        return type("Admission", (), {"decide": staticmethod(lambda alias: type(
            "Decision", (), {"allowed": True, "alias": alias, "reason": ""})()), "driver_admission": None,
            "evidence": staticmethod(lambda **_kwargs: {})})()

    _Capturing.sent = []
    monkeypatch.setattr(runtime_choice, "configured_runtimes", runtimes)
    monkeypatch.setattr(dispatch_admission, "resolve_workspace_admission", workspace_admission)
    monkeypatch.setattr(providers, "get_provider", lambda **runtime: _Capturing(**runtime))
    return _Capturing.sent


@pytest.mark.asyncio
async def test_a_flow_an_integration_invokes_masks_person_names_before_its_model_call(
    client, auth_headers, db, tickets, platform_model, monkeypatch,  # noqa: F811
):
    monkeypatch.setattr(ner_settings, "installed_languages", lambda: ("de",))
    monkeypatch.setattr(ner, "_engine", lambda _language: _Engine())
    admin = await admin_user(db)
    workspace_id = await run_workspace(db, admin)
    await connect(db, workspace_id)
    workflow_key = await publish_phased(db, DAILY_BRIEF)
    await db.commit()
    base = f"/api/v1/workspaces/{workspace_id}/content-handling"
    assert (await client.put(f"{base}/ner-languages", json={"languages": ["de"]},
                             headers=auth_headers)).status_code == 200
    assert (await client.put(f"{base}/person_name", json={"action": "mask"}, headers=auth_headers)).status_code == 200
    _integration, key = await integration_key(client, auth_headers, workspace_id, ["write"])

    started = await client.post(f"/api/v1/workspaces/{workspace_id}/invocations",
                                json={"target": {"kind": "workflow", "key": workflow_key}, "input": {}}, headers=key)

    assert started.status_code == 202, started.text
    run = (await db.execute(select(WorkflowRun).where(WorkflowRun.project_id == workspace_id))).scalar_one()
    assert run.context.get("composed"), run.context
    sent = json.dumps(platform_model)
    assert f"{NAME}\\\"" not in sent and "[PERSON #" in sent
