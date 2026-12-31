from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.tool_contracts.context import ToolContext

from ..run_capability.worker_profiles import worker_tool_context_state
from .failure import connection_success, exception_failure


def _build_health_context(config: dict[str, Any], db: Any = None) -> ToolContext:
    return ToolContext(
        user_id="connector-health",
        project_ids=[],
        roles=["admin"],
        session_id="connector-health",
        project_config=config,
        workspace_root=str(Path.cwd()),
        run_capability=worker_tool_context_state("connector_health_check"),
        db=db,
    )


async def test_aws_connection(
    config: dict[str, Any],
    *,
    which_fn: Callable[[str], str | None] | None = None,
    db: Any = None,
) -> dict[str, Any]:
    from ...tools.connectors import aws_core

    context = _build_health_context(config, db)
    try:
        await aws_core.read_aws_caller_identity(context)
    except Exception as exc:
        return exception_failure("AWS", exc)
    return connection_success("Connected to AWS.")


async def test_azure_connection(config: dict[str, Any], *, db: Any = None) -> dict[str, Any]:
    from ...tools.connectors import azure

    raw_subscriptions = config.get("azure_subscription_ids")
    if isinstance(raw_subscriptions, list):
        subscriptions = [str(item).strip() for item in raw_subscriptions if str(item).strip()]
    else:
        subscriptions = [
            item.strip() for item in str(raw_subscriptions or "").replace(",", "\n").splitlines() if item.strip()
        ]
    if not subscriptions:
        return {"ok": False, "summary": "azure_subscription_ids is required."}
    context = _build_health_context(config, db)
    try:
        visible = await azure.count_azure_resource_groups(context, subscriptions[0])
    except Exception as exc:
        return exception_failure("Azure", exc)
    return connection_success("Connected to Azure.", counts={"visible_resource_groups": visible})


async def test_gcp_connection(config: dict[str, Any], *, db: Any = None) -> dict[str, Any]:
    from ...tools.connectors import gcp, gcp_core

    context = _build_health_context(config, db)
    try:
        visible = await gcp.probe_gcp_projects(context, await gcp_core.gcp_json_headers(context))
    except Exception as exc:
        return exception_failure("GCP", exc)
    return connection_success("Connected to GCP.", counts={"visible_projects": visible})
