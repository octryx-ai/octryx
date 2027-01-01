"""Provider auth and secret resolution helpers for control plane."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import LLMProvider
from ..provider_credentials import (
    CONTROL_PLANE_PROVIDER_TOOL_PREFIX,
    DEFAULT_PROVIDER_SECRET_KEY,
    PROVIDER_CREDENTIAL,
    provider_secret_scope,
    provider_secret_tool_name,
)


async def resolve_provider_api_key(
    db: AsyncSession,
    provider: LLMProvider | None,
    *,
    settings: Any,
    get_secret_value_func: Any,
) -> str | None:
    if not provider:
        return settings.openrouter_api_key
    if getattr(provider, "api_key_secret_ref", None):
        secret_value = await get_secret_value_func(db, secret_id=provider.api_key_secret_ref, purpose=PROVIDER_CREDENTIAL)
        if secret_value:
            return secret_value
    tool_name, field_name = provider_secret_scope(provider)
    return await get_secret_value_func(db, tool_name=tool_name, field_name=field_name, project_id=None,
                                       purpose=PROVIDER_CREDENTIAL)


def get_provider_auth_mode(provider: LLMProvider | None) -> str:
    return str(getattr(provider, "auth_mode", "") or "").strip().lower() or "api_key"


# The secret names are owned by ``provider_credentials``; admin and the tests still read them from here.
__all__ = [
    "CONTROL_PLANE_PROVIDER_TOOL_PREFIX",
    "DEFAULT_PROVIDER_SECRET_KEY",
    "PROVIDER_CREDENTIAL",
    "get_provider_auth_mode",
    "provider_secret_scope",
    "provider_secret_tool_name",
    "resolve_provider_api_key",
]
