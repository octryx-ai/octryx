"""How a provider row's stored credential is named and read; the caller passes the secret reader."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from ..models import LLMProvider

CONTROL_PLANE_PROVIDER_TOOL_PREFIX = "control_plane_provider"
DEFAULT_PROVIDER_SECRET_KEY = "default"
# The purpose every read of a provider credential is audited under.
PROVIDER_CREDENTIAL = "provider.credential"

SecretReader = Callable[..., Awaitable[str | None]]


def provider_secret_tool_name(provider: LLMProvider | None) -> str:
    provider_key = provider.id if provider else DEFAULT_PROVIDER_SECRET_KEY
    return f"{CONTROL_PLANE_PROVIDER_TOOL_PREFIX}:{provider_key}"


def provider_secret_scope(provider: LLMProvider | None, field_name: str = "api_key") -> tuple[str, str]:
    return (provider_secret_tool_name(provider), field_name)


async def resolve_gateway_virtual_key(
    db: AsyncSession, provider: LLMProvider, *, get_secret_value_func: SecretReader
) -> str | None:
    # Only the row's own secret reference: a gateway never falls back to a scoped or environment key.
    secret_ref = str(getattr(provider, "api_key_secret_ref", "") or "").strip()
    if not secret_ref:
        return None
    value = await get_secret_value_func(db, secret_id=secret_ref, purpose=PROVIDER_CREDENTIAL)
    return str(value or "").strip() or None


__all__ = [
    "CONTROL_PLANE_PROVIDER_TOOL_PREFIX",
    "DEFAULT_PROVIDER_SECRET_KEY",
    "PROVIDER_CREDENTIAL",
    "SecretReader",
    "provider_secret_scope",
    "provider_secret_tool_name",
    "resolve_gateway_virtual_key",
]
