import pytest
from sqlalchemy import select

from app.models import User
from tests.knowledge_evidence_seed_support import seed_workspace
from tests.services.auth.api_key_support import key_headers


@pytest.mark.parametrize("bearer", [True, False])
async def test_scoped_key_reaches_form_validation(client, db, bearer):
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    workspace = await seed_workspace(db)
    headers = await key_headers(db, admin.id, ["knowledge:write"], project_id=workspace)
    if bearer:
        headers = {"Authorization": "Bearer " + headers["X-API-Key"]}
    url = f"/api/v1/workspaces/{workspace}/knowledge/sources"
    # Missing fields distinguish successful admission from a write.
    response = await client.post(url, files={"file": ("empty.pdf", b"")}, headers=headers)
    assert response.status_code == 422
    refused = await client.post(url, files={"file": ("empty.pdf", b"")}, headers={"Authorization": "Bearer invalid"})
    assert refused.status_code == 401
