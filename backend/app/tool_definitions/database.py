"""Installed database tool schemas."""

from .installed import contributed


def get_database_definitions() -> dict[str, dict]:
    return contributed("database")
