"""The provider package's public view of the driver catalog in ``app.agent.contracts.provider_drivers``."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from app.agent.contracts.provider_drivers import (
    DRIVER_SPECS,
    SUPPORTED_DRIVERS_MESSAGE,
    ProviderDriverSpec,
    get_driver_spec,
    infer_provider_runtime,
    list_driver_specs,
    list_supported_driver_names,
    provider_supports_model_sync,
)


def serialize_driver_spec(spec: ProviderDriverSpec) -> dict[str, Any]:
    return asdict(spec)


__all__ = [
    "DRIVER_SPECS",
    "SUPPORTED_DRIVERS_MESSAGE",
    "ProviderDriverSpec",
    "get_driver_spec",
    "infer_provider_runtime",
    "list_driver_specs",
    "list_supported_driver_names",
    "provider_supports_model_sync",
    "serialize_driver_spec",
]
