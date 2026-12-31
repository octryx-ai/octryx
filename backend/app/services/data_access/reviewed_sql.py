"""Reviewed SQL access through connections, table clauses and the database text filter."""

from __future__ import annotations

from ...db.reviewed_text_sql import TEXT_SQL_MODULES, module_path

CONNECTION_READ_MODULES: dict[str, str] = {
    "code-intelligence-sdk/src/octryx_code_intelligence/delivery_postgres.py": (
        "Read-only index catalog checks on the operator connection, bound identifiers and transaction-local limits"
    ),
    "app/db/core.py": "schema creation at init_db and SQLite transaction state before savepoints",
    "app/orm/read_filter.py": "the viewer's hidden Workspaces and granted sessions",
    "app/db/schema_readiness.py": "transaction-scoped shared schema lock and Alembic revision only",
    "app/db/sqlite.py": "SQLite pragmas and WAL checkpoints",
    "app/db/startup.py": "the startup advisory lock",
    "app/models/project/private_guard.py": "a Workspace's access mode, to refuse Work rows in a private Workspace",
    "app/models/session/session.py": "a session's owner, as a user message's author when none is named, at insert",
    "app/models/runtime/catalog_key.py": "a model's provider name and the catalog keys taken, at insert",
    "app/services/data_access/machine_principal.py":
        "an integration's owner and Workspace, before its credential is checked; never returned",
    "app/services/model_gateway/bundled_litellm.py":
        "whether the bundled LiteLLM's own database exists, in the server's maintenance database, at migrate",
    "app/services/database_tool/execution.py": "an admin-defined query against a customer's external database",
    "app/services/database_tool/connection_probe.py": "SELECT 1 against a customer's external database",
    "app/models/runtime/trigger_outbox.py":
        "the trigger outbox rows a producer's flush collected (insert, duplicates dropped) and their sync-burst mark "
        "before its commit; writes only, in the producer's own transaction",
    "app/models/runtime/trigger_work_items.py":
        "a Work item event's labels in its producer's flush, before a request may have its viewer: the Workspace's "
        "desk binding and whether the item's sync ever completed; stored on the event only, never returned",
    "app/services/workflow_runs/run_events.py":
        "a trigger event's labels in its producer's flush, before a request may have its viewer: the Workspace's data "
        "class and desk binding, a Work item's system; stored on the event only, never returned",
    "app/services/decisions/approvals.py":
        "the decision timeline record of an approval, written in its flush: the requester's name and the session's "
        "Workspace, both stored on the record only",
    "app/services/devices/runner_queue.py":
        "the oldest chat turns waiting for any server runner (id, owner, Workspace) and their compare-and-set claim; "
        "an idle runner reads as nobody, and each claimed turn is admitted as its owner",
    "app/services/runner_access/runner_tenant.py":
        "the owner and Workspace of one server runner's active or open jobs, keyed to that verified device; the "
        "runner's account is a member of nothing, so its channel, gateway and admission name the turn's owner",
    "app/services/observability/health_checks.py":
        "SELECT 1 reachability probes, and whether any connector of any Workspace is in error (a yes or no)",
    "app/services/secret/access.py":
        "whether the caller's transaction has written, and the access audit row written in that transaction",
    "app/services/secret/release.py":
        "which tables still hold a secret before it is released; returns table names, never rows",
}

TABLE_CLAUSE_MODULES: dict[str, str] = {
    "app/services/workspace_access/private_workspace.py":
        "whether a Workspace or a session's Workspace is private and whose, for checks that refuse other people's",
}


__all__ = ["CONNECTION_READ_MODULES", "TABLE_CLAUSE_MODULES", "TEXT_SQL_MODULES", "module_path"]
