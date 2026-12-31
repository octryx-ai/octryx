"""The coded 422 answers for config values that may not be stored in ``Project.config``."""

from __future__ import annotations

from collections.abc import Sequence

from fastapi import HTTPException

CODE_CONNECTION_KEY_REFUSED = "project_config_connection_key"


def connection_keys_refusal(refused: Sequence[str]) -> HTTPException:
    return HTTPException(
        status_code=422,
        detail={"errors": [{
            "code": CODE_CONNECTION_KEY_REFUSED,
            "message": "Connection fields belong to the Workspace's connector connection, not the project "
            f"config: {', '.join(refused)}.",
        }]},
    )


def config_field_refusal(code: str, field: str) -> HTTPException:
    return HTTPException(status_code=422, detail={"errors": [{"code": code, "field": field}]})


__all__ = ["CODE_CONNECTION_KEY_REFUSED", "config_field_refusal", "connection_keys_refusal"]
