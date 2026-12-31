"""A seat call obeys its grant's Workspace binding like every gateway call: only a null binding is unrestricted, an empty
or malformed one grants nothing."""

# ruff: noqa: F811  (the shared ``anthropic`` fixture is imported, then requested by name)
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models import AgentPresence, OAuthGrant
from app.models.security.device import UserDevice
from app.time_utils import utc_now
from tests.agent_gateway.seat_presence_support import SEAT, _body, _seat_headers, _seat_session
from tests.agent_gateway.seat_upstream_support import anthropic  # noqa: F401 - fixture

OWN = "<own workspace>"  # replaced by the session's Workspace id


def _binding(template, workspace_id: str):
    if isinstance(template, list):
        return [item.replace(OWN, workspace_id) if isinstance(item, str) else item for item in template]
    return template.replace(OWN, workspace_id) if isinstance(template, str) else template


async def _seat_grant(db, workspace_id: str) -> OAuthGrant:
    row = (await db.execute(select(AgentPresence).where(AgentPresence.project_id == workspace_id))).scalar_one()
    return await db.get(OAuthGrant, row.seat_grant_id)


def _assert_refused(response, upstream) -> None:
    assert response.status_code == 403, response.text
    assert "workspace_not_authorized" in response.json()["error"]["message"]
    assert upstream.requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize("template", [None, [OWN], [f" {OWN} "], ["another-workspace", OWN]],
                         ids=["null", "own", "padded", "several"])
async def test_a_binding_that_covers_the_workspace_is_served(client, db, anthropic, template):
    workspace_id, _user_id, gateway, credential = await _seat_session(client, db)
    (await _seat_grant(db, workspace_id)).project_ids = _binding(template, workspace_id)
    await db.commit()

    response = await client.post(SEAT, json=_body(), headers=_seat_headers(gateway, credential))

    assert response.status_code == 200, response.text
    assert len(anthropic.requests) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "template",
    [[], ["another-workspace"], "", OWN, {}, {"id": OWN}, 0, False, [OWN, ""], [OWN, "  "], [OWN, None], [OWN, 7]],
    ids=["empty", "other", "empty-string", "string", "empty-object", "object", "zero", "false", "blank-entry",
         "space-entry", "null-entry", "number-entry"],
)
async def test_an_empty_foreign_or_malformed_binding_is_refused(client, db, anthropic, template):
    workspace_id, _user_id, gateway, credential = await _seat_session(client, db)
    (await _seat_grant(db, workspace_id)).project_ids = _binding(template, workspace_id)
    await db.commit()

    response = await client.post(SEAT, json=_body(), headers=_seat_headers(gateway, credential))

    _assert_refused(response, anthropic)


@pytest.mark.asyncio
async def test_the_binding_of_a_renewed_device_grant_applies(client, db, anthropic):
    workspace_id, user_id, gateway, credential = await _seat_session(client, db)
    old = await _seat_grant(db, workspace_id)
    device = UserDevice(owner_user_id=user_id, name="mac", name_key="mac", os="macos", public_key="k")
    db.add(device)
    await db.flush()
    new = OAuthGrant(id=str(uuid.uuid4()), user_id=user_id, client_id=old.client_id, scopes=old.scopes,
                     device_id=device.id, project_ids=[])
    db.add(new)
    await db.flush()
    old.device_id, old.revoked_at, device.grant_id = device.id, utc_now(), new.id
    await db.commit()

    response = await client.post(SEAT, json=_body(), headers=_seat_headers(gateway, credential))

    _assert_refused(response, anthropic)
