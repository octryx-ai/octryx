"""Bind workflow documentation to this package's connection, format and durable configuration."""

from app.services.confluence_connector.instance import confluence_instance as instance

SPACE_SETTING = "confluence_space_key"
CONNECTION_MISSING = "no_confluence_connection"


async def serve(db, run, space_key):
    from app.services.workflow_runs.documentation.serving_connection import served_confluence

    return await served_confluence(db, run, space_key)


def space_allowed(config, space_key):
    from app.services.workflow_runs.documentation.serving_connection import space_allowed as allowed

    return allowed(config, space_key)


def body_digest(body: str) -> str:
    from app.services.workflow_runs.documentation.confluence_v2_storage import approved_body_digest

    return approved_body_digest(body)


__all__ = ["CONNECTION_MISSING", "SPACE_SETTING", "body_digest", "instance", "serve", "space_allowed"]
