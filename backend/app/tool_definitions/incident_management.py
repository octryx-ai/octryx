"""Installed incident management tool schemas."""

from .installed import contributed


def get_incident_management_definitions() -> dict[str, dict]:
    return contributed("incident_management")
