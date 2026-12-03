from __future__ import annotations

import pytest

pytestmark = pytest.mark.asyncio


async def test_the_api_reference_is_for_signed_in_callers_only(client, auth_headers):
    for path in ("/openapi.json", "/docs", "/redoc"):
        assert (await client.get(path)).status_code == 404, path
    assert (await client.get("/api/v1/openapi.json")).status_code == 401
    signed_in = await client.get("/api/v1/openapi.json", headers=auth_headers)
    assert signed_in.status_code == 200
    assert "/api/v1/workspaces/{workspace_id}/invocations" in signed_in.json()["paths"]
    page = await client.get("/api/v1/docs", headers=auth_headers)
    assert page.status_code == 200 and "/api/v1/openapi.json" in page.text
