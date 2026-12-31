"""Confluence and Jira: named connections bound to space keys and project keys."""

from __future__ import annotations

from app.services.named_connections.descriptor import (
    CASE_UPPER,
    UNSCOPED_DEFAULT,
    Allowlist,
    Binding,
    ConnectorDescriptor,
)
from app.services.named_connections.descriptors._preset_unit import preset_unit
from app.services.named_connections.descriptors.atlassian import complete_unit

FORM_ATLASSIAN = "atlassian_auth"


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _confluence_keys(tool_name: str, params: dict) -> tuple[str, ...]:
    return (_text(params.get("space_key")),)


CONFLUENCE = ConnectorDescriptor(
    connector="confluence",
    binding=Binding("space", "Spaces", r"~?[A-Za-z0-9_]{1,64}", CASE_UPPER, "SPACE1, SPACE2"),  # Source Sync's rule
    fields=preset_unit("confluence"),
    usable_field="confluence_url",
    request_keys=_confluence_keys,
    allowlist=Allowlist("confluence_allowed_spaces", serves_unlisted=False, single_key_field="confluence_space_key"),
    unscoped=UNSCOPED_DEFAULT,
    fan_out_tools=frozenset({"search_confluence"}),
    named_drops=("confluence_space_key",),
    complete=complete_unit("confluence"),
    form=FORM_ATLASSIAN,
    lists_visible_scopes=True,
)
