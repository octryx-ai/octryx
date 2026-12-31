"""Installed observability tool schemas."""

from .installed import contributed


def get_observability_definitions() -> dict[str, dict]:
    return contributed("observability")
