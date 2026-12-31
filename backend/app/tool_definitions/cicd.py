"""Installed cicd tool schemas."""

from .installed import contributed


def get_cicd_definitions() -> dict[str, dict]:
    return contributed("cicd")
