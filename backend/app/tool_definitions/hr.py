"""Installed hr tool schemas."""

from .installed import contributed


def get_hr_definitions() -> dict[str, dict]:
    return contributed("hr")
