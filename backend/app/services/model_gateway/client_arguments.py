"""The client arguments of one gateway provider row, for the gateway's own calls through it."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import LLMProvider
from ..provider_credentials import resolve_gateway_virtual_key
from ..secret import get_secret_value
from .litellm.project_admission import PROJECT_ADMISSION_KWARG, UNVERIFIED_PROJECT_ADMISSION


async def gateway_client_kwargs(db: AsyncSession, provider: LLMProvider) -> dict[str, Any]:
    # No Workspace is named here, so the admission is the unverified one: a client built from these arguments can
    # list models, and every dispatch through it is denied.
    return {
        "provider_name": provider.name,
        "driver": provider.driver,
        "endpoint_url": provider.endpoint_url,
        "config_json": provider.config_json,
        "api_key": await resolve_gateway_virtual_key(db, provider, get_secret_value_func=get_secret_value),
        "auth_mode": provider.auth_mode,
        PROJECT_ADMISSION_KWARG: UNVERIFIED_PROJECT_ADMISSION,
    }


__all__ = ["gateway_client_kwargs"]
