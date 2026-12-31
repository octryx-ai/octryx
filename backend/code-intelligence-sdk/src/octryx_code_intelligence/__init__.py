"""Static, revision-bound dependency and change analysis."""

from .changes import resolve_changes
from .deployment import configuration_graph
from .deployment_mounts import runtime_roots_from_mounts
from .diffs import read_diff
from .external_analysis import ExternalAnalysis, analyze_external, external_code_graph
from .external_manifest import ExternalConfig, load_external_config
from .external_schema import SchemaBinding, bind_schemas
from .python_graph import python_graph
from .resources import resource_graph
from .runtime_gaps import RuntimeGap, RuntimeGapReport, runtime_reference_gaps
from .runtime_profile import RuntimeProfile
from .snapshot import Link, Ref, Snapshot, Workspace
from .sql_gaps import MissingTable, SqlGap, SqlGapReport, SqlGapsIncompleteError, sql_reference_gaps
from .sql_manifest import SQL_PLAN_PATH, load_sql_plan
from .sql_plan import SqlDatabase, SqlPlan
from .traversal import Walk, explore

__all__ = [
    "ExternalAnalysis",
    "ExternalConfig",
    "RuntimeProfile",
    "SchemaBinding",
    "analyze_external",
    "bind_schemas",
    "external_code_graph",
    "load_external_config",
    "configuration_graph",
    "Link",
    "Ref",
    "Snapshot",
    "MissingTable",
    "RuntimeGap",
    "RuntimeGapReport",
    "runtime_reference_gaps",
    "SqlGap",
    "SqlGapReport",
    "SqlGapsIncompleteError",
    "sql_reference_gaps",
    "SqlDatabase",
    "SqlPlan",
    "SQL_PLAN_PATH",
    "load_sql_plan",
    "runtime_roots_from_mounts",
    "Walk",
    "Workspace",
    "explore",
    "python_graph",
    "read_diff",
    "resolve_changes",
    "resource_graph",
]
