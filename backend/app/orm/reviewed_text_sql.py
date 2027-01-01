"""The modules whose text SQL the read filter lets through, each reviewed for what it reads. Reads the filter never sees
are listed in ``services/data_access/reviewed_sql.py``; ``tests/guards/test_data_viewer.py`` keeps both lists exact."""

from __future__ import annotations

TEXT_SQL_MODULES: dict[str, str] = {
    "app/db/core.py": "schema introspection at init_db and SQLite BEGIN IMMEDIATE before savepoints",
    "app/db/schema_readiness.py": "transaction-scoped shared schema lock and Alembic revision only",
    "app/db/sqlite.py": "SQLite pragmas and WAL checkpoints",
    "app/db/startup.py": "the startup advisory lock",
    "app/runtime_setup.py": "resets circuit_breaker_states, a platform table without a Workspace",
    "app/services/gateway_actions/sessions.py": "an advisory lock",
    "app/services/database_tool/execution.py": "an admin-defined query against a customer's external database",
    "app/services/database_tool/connection_probe.py": "SELECT 1 against a customer's external database",
    "app/services/model_gateway/bundled_litellm.py":
        "whether the bundled LiteLLM's own database exists, in the server's maintenance database, at migrate",
    "app/services/knowledge/evidence_index/postgres_client.py":
        "the Postgres evidence index, outside the ORM; every statement is bound to the project_id its caller "
        "authorized through the filtered ORM",
    "app/services/knowledge/ledger/advisory_locks.py": "an advisory lock",
    "app/services/knowledge/temporal/postgres_extraction.py":
        "kg_edge of the temporal graph, outside the ORM, bound to the project_id being extracted",
    "app/services/knowledge/temporal/postgres_extraction_graph.py":
        "kg_node and kg_edge of the temporal graph, outside the ORM, bound to the project_id being extracted",
    "app/services/knowledge/temporal/postgres_graph.py":
        "kg_node and kg_edge reads, outside the ORM, bound to the project_id its caller authorized",
    "app/services/observability/health_checks.py": "SELECT 1 reachability probes",
    "app/services/plugins/image.py": "an advisory lock",
    "app/services/secret/access.py": "whether the caller's transaction has written (its transaction id), no table",
}


def module_path(module: str) -> str:
    return module.replace(".", "/") + ".py"


__all__ = ["TEXT_SQL_MODULES", "module_path"]
