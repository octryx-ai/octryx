"""Which stored declarations reach the contract resolver."""

from __future__ import annotations

import pytest

from app.services.code_intelligence import contract_inputs
from app.services.code_intelligence.contract_inputs import load_declarations
from tests.services.code_intelligence.contract_inputs_support import add_profile, declaration
from tests.services.code_intelligence.workspace_graph_support import add_repository, add_workspace

pytestmark = pytest.mark.asyncio

OLD, NEW = "a" * 40, "b" * 40


async def _pair(db):
    workspace = await add_workspace(db)
    consumer, provider = await add_repository(db, workspace, "web"), await add_repository(db, workspace, "api")
    scope = {"workspace_id": workspace, "repository_ids": [consumer.id, provider.id]}
    return scope, consumer, provider, declaration((consumer.id, NEW), (provider.id, OLD))


async def test_declarations_are_read_once_and_without_claims(db, auth_user):
    scope, consumer, provider, row = await _pair(db)
    claims = {"http_contracts": [{"side": "consumer"}], "verified": True, "complete": True}
    await add_profile(db, consumer, auth_user, [{**row, **claims}, {"repository": "shared-library"}, "text"])
    await add_profile(db, provider, auth_user, [row])
    assert await load_declarations(db, **scope) == [row]


async def test_an_index_run_is_an_exact_revision(db, auth_user):
    scope, consumer, _, row = await _pair(db)
    row["consumer_revision"] = "run:01234567-89ab-cdef-0123-456789abcdef"
    await add_profile(db, consumer, auth_user, [row])
    assert await load_declarations(db, **scope) == [row]


@pytest.mark.parametrize(
    "changes",
    [
        {"consumer_revision": "main"},
        {"provider_revision": "abc1234"},
        {"provider_revision": "A" * 40},
        {"provider_revision": "run:latest"},
        {"consumer_line": "5"},
        {"method": "get"},
        {"provider": "missing"},
    ],
)
async def test_inexact_or_malformed_declarations_are_dropped(db, auth_user, changes):
    scope, consumer, _, row = await _pair(db)
    await add_profile(db, consumer, auth_user, [{**row, **changes}])
    assert await load_declarations(db, **scope) == []


async def test_declarations_never_widen_the_authorized_scope(db, auth_user):
    scope, consumer, provider, row = await _pair(db)
    third = await add_repository(db, scope["workspace_id"], "third")
    foreign = await add_repository(db, await add_workspace(db), "foreign")
    await add_profile(db, consumer, auth_user, [{**row, "provider": third.id}, {**row, "provider": foreign.id}])
    everything = {**scope, "repository_ids": [*scope["repository_ids"], third.id, foreign.id]}
    assert await load_declarations(db, **scope) == []
    assert await load_declarations(db, **everything) == [{**row, "provider": third.id}]
    provider.config_json = third.config_json = {"operation_policy": {"read": False}}
    await db.flush()
    assert await load_declarations(db, **everything) == []


async def test_only_active_profiles_of_a_participating_repository_count(db, auth_user):
    scope, consumer, _, row = await _pair(db)
    third = await add_repository(db, scope["workspace_id"], "third")
    everything = {**scope, "repository_ids": [*scope["repository_ids"], third.id]}
    await add_profile(db, consumer, auth_user, [row], is_active=False)
    await add_profile(db, consumer, auth_user, [row], project_id=None)
    await add_profile(db, consumer, auth_user, [row], project_id=await add_workspace(db))
    await add_profile(db, third, auth_user, [row])
    assert await load_declarations(db, **everything) == []


async def test_the_number_of_declarations_is_bounded(db, auth_user, monkeypatch):
    monkeypatch.setattr(contract_inputs, "MAX_LOADED_DECLARATIONS", 2)
    scope, consumer, _, row = await _pair(db)
    rows = [{**row, "consumer_line": line} for line in (1, 2, 3)]
    await add_profile(db, consumer, auth_user, rows)
    assert await load_declarations(db, **scope) == rows[:2]
