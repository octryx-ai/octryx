"""Canonical package surface for design delivery synchronization."""


from app.connector_registry import provider_paths

__path__.extend(provider_paths(__name__))

from .schedule_task import create_design_trace_sync_workflow_task  # noqa: E402
from .service import (  # noqa: E402
    _normalize_text,
    run_design_trace_sync_workflow,
    sync_checkpoint_traceability,
    sync_release_traceability,
)
from .sources import source_attribute  # noqa: E402
from .workflows import (  # noqa: E402
    delete_project_design_trace_sync_template,
    get_project_design_trace_sync_workflows,
    list_design_trace_sync_templates,
    list_project_design_trace_sync_templates,
    normalize_design_trace_sync_workflows,
    normalize_match_rules,
    update_project_design_trace_sync_workflows,
    upsert_project_design_trace_sync_template,
)

__getattr__ = source_attribute


__all__ = [
    "_normalize_text",
    "create_design_trace_sync_workflow_task",
    "delete_project_design_trace_sync_template",
    "get_project_design_trace_sync_workflows",
    "list_design_trace_sync_templates",
    "list_project_design_trace_sync_templates",
    "normalize_design_trace_sync_workflows",
    "normalize_match_rules",
    "run_design_trace_sync_workflow",
    "sync_checkpoint_traceability",
    "sync_release_traceability",
    "update_project_design_trace_sync_workflows",
    "upsert_project_design_trace_sync_template",
]
