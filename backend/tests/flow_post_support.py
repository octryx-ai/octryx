"""Stand-ins for Post tests: a Workspace member, a Teams channel bound through the bot, and the bot itself (its send
recorded, never sent). The Workspace is classified so a target's ceiling has something to compare with."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models import ChannelConfig, Project, UserProject
from app.services.flows.post_targets import bind_channel
from tests.devices.device_support import member_with_headers
from tests.flow_support import SOURCE, connect

FLOWS = "/api/v1/team-flows"
WORKSPACE = "acme-orders"


async def person(client, db, role: str) -> tuple[object, dict, str]:
    project = (await db.execute(select(Project).where(Project.name == WORKSPACE))).scalar_one()
    project.config = {**dict(project.config or {}), "data_policy": {"classification": "internal"}}
    await connect(db, project.id)
    user, headers = await member_with_headers(client, db, f"post-{role}-{uuid.uuid4().hex[:6]}")
    db.add(UserProject(user_id=user.id, project_id=project.id, role=role))
    await db.flush()
    return user, headers, project.id


async def teams_channel(db, workspace_id: str) -> ChannelConfig:
    config = ChannelConfig(plugin_id="msteams", name="Octryx bot", project_id=workspace_id, enabled=True, config="{}")
    db.add(config)
    await db.flush()
    return config


async def bound_target(db, workspace_id: str, owner_id: str, name: str = "team-daily") -> str:
    config = await teams_channel(db, workspace_id)
    target, _bound = await bind_channel(
        db, project_id=workspace_id, channel_config_id=config.id, name=name, owner_user_id=owner_id,
        reference=f"thread|https://smba.example.test/emea/|tenant-1|team-1|19:{name}@thread.tacv2")
    return target.id


def flow_body(workspace_id: str, **params) -> dict:
    return {"workspace_id": workspace_id, "name": "Team daily", "template": "daily_brief",
            "params": {"sources": [{"step": "yesterday", "title": "Yesterday", "source": SOURCE}], **params}}


@pytest.fixture
def teams_bot(monkeypatch):
    from app.plugins import plugin_manager

    state = SimpleNamespace(sent=[], answer=True)

    async def send_message(target, content, **_kwargs):
        state.sent.append((target, content))
        return state.answer

    bot = SimpleNamespace(plugin_id="msteams", send_message=send_message)
    monkeypatch.setattr(plugin_manager, "get_channel", lambda _channel_id: bot)
    return state
