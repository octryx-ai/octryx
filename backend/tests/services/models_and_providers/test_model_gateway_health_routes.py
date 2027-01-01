from __future__ import annotations

import httpx
import pytest
from fastapi import HTTPException

from app.services.model_gateway.health import state
from app.services.provider_setup import bundled_litellm, bundled_routes

URL = "http://127.0.0.1:4000"


@pytest.fixture
def bundled(monkeypatch, tmp_path):
    key_file = tmp_path / "master"
    key_file.write_text("sk-master")
    monkeypatch.setenv(bundled_litellm.URL_ENV, URL)
    monkeypatch.setenv(bundled_litellm.MASTER_KEY_FILE_ENV, str(key_file))
    state.record_probe(state.origin_of(URL), ok=False, state="gateway_unreachable")


@pytest.mark.asyncio
async def test_admin_models_shows_the_gateway_down_with_its_last_error(client, auth_headers, bundled):
    response = await client.get("/admin/chat/api/panel/model-gateway/health", headers=auth_headers)
    assert response.status_code == 200, response.text
    health = response.json()["health"]
    assert (health["state"], health["last_failure"]["reason"]) == ("down", state.REASON_PROBE_UNREACHABLE)
    assert health["down_since"]


@pytest.mark.asyncio
async def test_the_chat_learns_only_whether_the_gateway_answers(client, auth_headers, bundled):
    response = await client.get("/admin/chat/api/model-gateway/state", headers=auth_headers)
    assert response.status_code == 200, response.text
    assert response.json() == {"state": "down"}
    assert (await client.get("/admin/chat/api/model-gateway/state")).status_code == 401


@pytest.mark.asyncio
async def test_a_silent_litellm_is_a_503_with_a_fixed_text_not_a_server_error(monkeypatch, bundled):
    original = httpx.AsyncClient

    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connect to 127.0.0.1:4000 failed", request=request)

    monkeypatch.setattr(bundled_routes.httpx, "AsyncClient",
                        lambda *a, **k: original(*a, **{**k, "transport": httpx.MockTransport(refused)}))
    with pytest.raises(HTTPException) as refusal:
        await bundled_routes._litellm("GET", "/model/info")
    assert (refusal.value.status_code, refusal.value.detail) == (503, "The bundled LiteLLM does not answer.")
