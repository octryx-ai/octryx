"""What the ``/admin/tools`` page shows: saved scripts, built-in tools and the connector forms."""

from __future__ import annotations

from typing import Any

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Project, SavedPythonScript, User
from ..services.script import list_saved_scripts
from ..services.secret import secret_ref_label
from ..services.tool_config import TOOL_CONFIG_PRESETS, build_tool_config_forms, list_tool_configs

__all__ = ["build_tools_context"]


def _built_in_tools() -> list[dict[str, str]]:
    from ..tools.registry import TOOL_REGISTRY

    tools = [{"name": tool.name, "description": getattr(tool, "description", "")} for tool in TOOL_REGISTRY.values()]
    return sorted(tools, key=lambda item: item["name"])


async def build_tools_context(
    request: Request,
    db: AsyncSession,
    *,
    user: User,
    script_id: str | None = None,
    project_id: str = "",
    tool_test_results: dict[str, dict] | None = None,
) -> dict[str, Any]:
    tool_config_entries = await list_tool_configs(db, project_id or None)
    tool_config_forms = build_tool_config_forms(tool_config_entries, project_id or None, tool_test_results)
    for form in tool_config_forms:
        form["secret_ref_labels"] = {
            field_name: secret_ref_label(secret_id) for field_name, secret_id in form.get("secret_refs", {}).items()
        }
    return {
        "request": request,
        "user": user,
        "scripts": await list_saved_scripts(db, active_only=False),
        "editing_script": await db.get(SavedPythonScript, script_id) if script_id else None,
        "built_in_tools": _built_in_tools(),
        "projects": (await db.execute(select(Project).order_by(Project.name.asc()))).scalars().all(),
        "selected_project_id": project_id,
        "tool_config_forms": tool_config_forms,
        "tool_config_presets": TOOL_CONFIG_PRESETS,
    }
