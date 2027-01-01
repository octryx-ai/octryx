"""Installed infrastructure tool schemas."""

from .installed import contributed


def get_infrastructure_definitions() -> dict[str, dict]:
    return contributed("infrastructure")
