"""Template binding is opt-in. Confirmed writes stay bound when the installed set changes."""

from types import SimpleNamespace

import pytest

from app.compatibility.work import LEGACY_SOURCE, LEGACY_TICKET, ticket_fields
from app.services.workflow_routing import ticket_start
from app.services.workflow_routing.phased_start_attempt import interrupted
from app.services.workflow_runs import seed_bindings


def test_removed_connector_never_redirects_confirmation(monkeypatch):
    replacement = SimpleNamespace(SOURCE="tracker")
    monkeypatch.setattr(ticket_start, "provider_modules", lambda **_: {"tracker": replacement})
    assert ticket_start.binding() is replacement
    assert ticket_start.binding({"ticket_source": "tracker", "ticket": {}}) is replacement
    assert ticket_start.binding({"ticket": {}}) is None
    assert ticket_start.binding({LEGACY_TICKET: {}}) is None
    with pytest.raises(ValueError, match="unavailable"):
        ticket_start.required({"ticket_source": LEGACY_SOURCE})


@pytest.mark.parametrize("source,field", [(LEGACY_SOURCE, LEGACY_TICKET), ("tracker", "ticket")])
def test_interrupted_dispatch_is_never_replayed(source, field):
    receipt = ticket_fields(source, {"state": "dispatching"}, "A")
    assert interrupted(receipt)[field]["state"] == "uncertain"


def _bind(monkeypatch, policies):
    specs = {key: SimpleNamespace(tools=[(1, key + "_read", "")], workflow_actions=True) for key in policies}
    monkeypatch.setattr(seed_bindings, "providers", lambda: specs)
    monkeypatch.setattr(seed_bindings, "provider_modules", lambda **_: {
        key: SimpleNamespace(SEED_BINDINGS=value) for key, value in policies.items()})
    config = {"action": "$provider.ticket.create", "tool_policy": {"allowlist": ["$provider.ticket.read"]}}
    seed_bindings.bound_templates([{"key": "flow", "definition": {"nodes": [{"config": config}]}}])
    return config


def test_ambiguous_or_absent_provider_cannot_mix_ticket_tools(monkeypatch):
    entries = {"ticket.read": "one_read", "ticket.create": "one.create"}
    resolved = _bind(monkeypatch, {"one": entries})
    assert resolved == {"action": "one.create", "tool_policy": {"allowlist": ["one_read"]}}
    conflict = _bind(monkeypatch, {"one": entries, "two": {"ticket.read": "two_read"}})
    assert conflict == _bind(monkeypatch, {})
    assert conflict["action"] == "$provider.ticket.create"
    assert conflict["tool_policy"]["allowlist"] == ["$provider.ticket.read"]


def test_foreign_tool_cannot_be_bound_by_another_pack(monkeypatch):
    with pytest.raises(ValueError, match="Foreign workflow"):
        _bind(monkeypatch, {"one": {"ticket.read": "other_read"}})


@pytest.mark.asyncio
async def test_wording_alone_never_publishes_a_replacement(db):
    from sqlalchemy import select

    from app.models import FlowDefinition, FlowDefinitionVersion
    from app.services.flow_definitions.seeding import phased_seeds, seed_phased_workflows
    from app.services.flow_seed_contract import definition_digest
    from tests.phased_workflow_fixtures import admin_user

    admin = await admin_user(db)
    seed = next(entry for entry in phased_seeds() if entry["key"] == "spec-writing")
    flow = (await db.execute(select(FlowDefinition).where(
        FlowDefinition.project_id.is_(None), FlowDefinition.key == seed["key"]))).scalar_one()
    version_id = flow.current_version_id
    version = await db.get(FlowDefinitionVersion, version_id)
    earlier = seed["definition"]
    nodes = {node["id"]: node for node in earlier["nodes"]}
    nodes["docs"]["label"] = "Spec page in Confluence (optional)"
    split = nodes["split"]["config"]["workflow_contract"]
    split["when_to_use"] = split["when_to_use"].replace("under an external epic", "under a Jira epic")
    version.definition_json = earlier
    version.runtime_settings = {**version.runtime_settings, "seed_digest": definition_digest(earlier)}
    await db.flush()
    await seed_phased_workflows(db, admin_user=admin)
    await db.refresh(flow)
    assert flow.current_version_id == version_id
    assert version.definition_json == earlier
