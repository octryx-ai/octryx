"""Installed connectors tool schemas."""

from ..installed import contributed


def get_connectors_definitions() -> dict[str, dict]:
    return contributed("connectors")
