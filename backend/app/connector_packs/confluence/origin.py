"""Identify the actual connection instance and an unambiguous page scope."""

from app.services.confluence_connector.instance import confluence_instance
from app.services.knowledge.sources.sync.confluence_scope import scope_space_keys


def container(external_id: str | None, scope: object) -> str | None:
    if not isinstance(scope, dict):
        return None
    spaces = {space for space in scope_space_keys(scope) if space}
    return next(iter(spaces)) if len(spaces) == 1 else None


def instance(read_base: str) -> str | None:
    return confluence_instance(read_base) or None
