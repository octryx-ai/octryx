"""The disposable PostgreSQL servers tests may use, named in the environment as ``OCTRYX_TEST_<NAME>``
(e.g. ``OCTRYX_TEST_POSTGRES_URL``); without the variable the PostgreSQL tests skip."""

from __future__ import annotations

import os

import pytest


def postgres_url(name: str = "POSTGRES_URL") -> str:
    return os.environ.get(f"OCTRYX_TEST_{name}") or ""


def postgres_requirement(name: str) -> pytest.MarkDecorator:
    if postgres_url(name):
        return pytest.mark.postgres
    reason = f"set OCTRYX_TEST_{name} to a disposable PostgreSQL database"
    if os.environ.get("OCTRYX_TEST_REQUIRE_POSTGRES") == "1":
        raise pytest.UsageError(reason)
    return pytest.mark.skipif(True, reason=reason)


__all__ = ["postgres_requirement", "postgres_url"]
