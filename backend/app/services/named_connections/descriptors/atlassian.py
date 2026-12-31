"""Document and ticket sources use named connections bound to space keys and project keys."""

from __future__ import annotations

from app.services.connector_auth.atlassian_modes import AtlassianAuthConfigError
from app.services.connector_auth.atlassian_validation import validate_auth_config

from ...tool_config.connection_fields import auth_mode_fields, target_fields
from ..descriptor import (
    UnitIncompleteError,
)

CODE_AUTH_INVALID = "atlassian_auth_invalid"


def complete_unit(tool_name: str):
    def check(config: dict) -> None:
        url_field, mode_field = target_fields(tool_name)[0], auth_mode_fields(tool_name)[0]
        for required in (url_field, mode_field):
            if config.get(required) in (None, "", [], {}):
                raise UnitIncompleteError(CODE_AUTH_INVALID, f"An own connection needs {required}.")
        try:
            validate_auth_config(tool_name, config)
        except AtlassianAuthConfigError as exc:
            raise UnitIncompleteError(exc.code, str(exc)) from None

    return check
