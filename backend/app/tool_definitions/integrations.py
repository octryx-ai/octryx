"""Installed integrations tool schemas."""

from .installed import contributed


def get_integrations_definitions() -> dict[str, dict]:
    return contributed("integrations")
