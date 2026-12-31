"""``post briefs here``: a person binds the Teams channel they write in as a place their Workspace's flows may post
to. The bot's conversation reference comes from the channel's own message, so only someone in the channel binds it."""

from __future__ import annotations

import re
from typing import Any

from fastapi import HTTPException

from ...models import User
from ...plugins.channels.teams_plugin_info import TEAMS_PLUGIN_ID
from .approval_commands import SENDER_UNRESOLVED_REPLY

POST_HERE = re.compile(r"^\s*post\s+briefs\s+here\s*[.!]?\s*$", re.IGNORECASE)


def is_post_here(content: str) -> bool:
    return bool(POST_HERE.match(content or ""))


def _reference(raw: dict[str, Any]) -> tuple[str, str] | None:
    data = dict(raw.get("channelData") or {})
    service_url = str(raw.get("serviceUrl") or "").strip()
    tenant = str(dict(data.get("tenant") or {}).get("id") or "").strip()
    team = str(dict(data.get("team") or {}).get("id") or "").strip()
    channel = dict(data.get("channel") or {})
    if not all((service_url, tenant, team, str(channel.get("id") or "").strip())):
        return None
    name = str(channel.get("name") or dict(data.get("team") or {}).get("name") or "Teams channel")
    return f"thread|{service_url}|{tenant}|{team}|{channel['id']}", name


async def bind_here(db, *, plugin, msg: dict, channel_id: str, project_id: str | None,
                    sender_user_id: str | None) -> str:
    from ..flow_access.authoring import require_flow_author
    from ..flows.post_targets import bind_channel

    if str(getattr(plugin, "plugin_id", "")) != TEAMS_PLUGIN_ID or str(msg.get("channel_type") or "") != "channel":
        return "Write this in the Teams channel the briefs should go to."
    if not sender_user_id:
        return SENDER_UNRESOLVED_REPLY
    if not project_id:
        return "This bot is not bound to a Workspace, so its channels take no briefs."
    reference = _reference(dict(msg.get("raw") or {}))
    if reference is None:
        return "Teams did not say which team and channel this is; nothing was bound."
    user = await db.get(User, sender_user_id)
    if user is None:
        return SENDER_UNRESOLVED_REPLY
    if not user.is_active:
        return "Your Octryx account is switched off, so it binds no channel."
    try:
        project = await require_flow_author(db, user, project_id)
    except HTTPException as error:
        detail = error.detail if isinstance(error.detail, dict) else {}
        return str(detail.get("message") or "You do not make flows in this bot's Workspace.")
    config_id = int(channel_id) if str(channel_id).isdigit() else None
    target, bound = await bind_channel(db, project_id=project.id, channel_config_id=config_id,
                                       reference=reference[0], name=reference[1], owner_user_id=sender_user_id)
    await db.commit()
    if not bound:
        return f"{target.name} already takes briefs from {project.name}."
    return f"{target.name} now takes briefs from flows of {project.name}. Pick it as the place to post in Work › Flows."


__all__ = ["bind_here", "is_post_here"]
