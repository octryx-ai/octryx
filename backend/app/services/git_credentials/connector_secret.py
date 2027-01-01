"""One secret field of the connection a call runs with: the configured value, else its stored secret."""

from __future__ import annotations

from typing import Any

from ...tool_contracts.context import ToolContext
from ..secret import get_secret_value, secret_ref_field_name


def _text(value: Any) -> str:
    return str(value or "").strip()


async def connector_secret_value(context: ToolContext, *, connector_name: str, field_name: str) -> str:
    config = context.project_config or {}
    raw_value = _text(config.get(field_name))
    if raw_value:
        return raw_value

    secret_ref = _text(config.get(secret_ref_field_name(field_name)))
    if not secret_ref or context.db is None:
        return ""
    value = await get_secret_value(
        context.db,
        secret_id=secret_ref,
        expected_tool_name=connector_name,
        expected_field_name=field_name,
        expected_project_id=None,
        purpose="connector.tool_call",
    )
    return _text(value)


__all__ = ["connector_secret_value"]
