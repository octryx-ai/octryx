"""The gateway builds the client arguments of its own provider rows, and the package edges that removed stay removed."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.agent.contracts.runtime_errors import ModelCatalogSyncError
from app.agent.providers import get_provider
from app.services import provider as provider_service
from app.services.control_plane_service import build_provider_client_kwargs_async
from app.services.gateway_contract.errors import GATEWAY_STATE_ALIAS_DENIED, LiteLLMGatewayError
from app.services.model_gateway.client_arguments import gateway_client_kwargs
from app.services.model_gateway.litellm.project_admission import PROJECT_ADMISSION_KWARG, UNVERIFIED_PROJECT_ADMISSION
from app.services.provider_setup import bundled_routes
from tests.control_plane_support import _set_provider_api_key_secret
from tests.guards._import_cycles import package_of
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import python_edges
from tests.model_gateway.conftest import gateway_provider

KEY = "sk-virtual-arguments"


async def _stored_provider(db):
    provider = gateway_provider(display_name="Arguments", api_key_secret_ref=None, is_global=True)
    db.add(provider)
    await db.flush()
    await _set_provider_api_key_secret(db, provider, KEY)
    await db.commit()
    return provider


@pytest.mark.asyncio
async def test_the_arguments_are_those_the_control_plane_gives_the_same_row(db):
    provider = await _stored_provider(db)
    own = await gateway_client_kwargs(db, provider)
    general = await build_provider_client_kwargs_async(db, provider)
    assert own["api_key"] == KEY
    assert own == {name: general[name] for name in own}


@pytest.mark.asyncio
async def test_a_row_without_a_secret_reference_gets_no_key(db):
    kwargs = await gateway_client_kwargs(db, gateway_provider(api_key_secret_ref=" "))
    assert kwargs["api_key"] is None


@pytest.mark.asyncio
async def test_a_client_built_from_the_arguments_dispatches_nothing(db):
    provider = await _stored_provider(db)
    kwargs = await gateway_client_kwargs(db, provider)
    assert kwargs[PROJECT_ADMISSION_KWARG] is UNVERIFIED_PROJECT_ADMISSION
    client = get_provider(**kwargs)
    try:
        with pytest.raises(LiteLLMGatewayError) as refused:
            client.content_route(client.config.aliases[0].alias)
        assert refused.value.gateway_state == GATEWAY_STATE_ALIAS_DENIED
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_the_route_sync_uses_the_arguments_and_keeps_the_typed_failure(db, monkeypatch):
    provider = await _stored_provider(db)
    seen: list[dict] = []

    class RefusedClient:
        async def list_models(self):
            raise ModelCatalogSyncError("auth_denied", "LiteLLM gateway model catalog probe failed.")

        async def close(self):
            return None

    def client_of(**kwargs):
        seen.append(kwargs)
        return RefusedClient()

    monkeypatch.setattr(provider_service, "get_provider_client", client_of)
    with pytest.raises(HTTPException) as failed:
        await bundled_routes._sync(db, provider)
    assert (failed.value.status_code, failed.value.detail["failure_state"]) == (401, "auth_denied")
    assert [kwargs["api_key"] for kwargs in seen] == [KEY] and KEY not in str(failed.value.detail)


REMOVED = (
    ("app.agent.providers", "app.services.provider"),
    ("app.services.provider", "app.services.control_plane"),
    ("app.services.model_gateway", "app.services.control_plane"),
    ("app.services.model_gateway", "app.services.control_plane_service"),
)


def test_the_removed_edges_stay_removed_and_the_credential_module_is_a_leaf():
    graph, _private = python_edges(index_sources(app_sources()))
    assert [(source, target) for source, target in REMOVED if target in graph[source]] == []
    assert package_of("app.services.provider_credentials") == "app.services.provider_credentials"
    assert graph["app.services.provider_credentials"] == {"app.models"}
