"""The conversion worker sleeps during retry delays and survives asynchronous polls."""

import asyncio
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from sqlalchemy.ext.asyncio import create_async_engine

from tests.alembic_model_parity_support import migrated_database, requires_postgres

CHART = Path(__file__).resolve().parents[4] / "deployment/helm/octryx"


@pytest.mark.skipif(not shutil.which("helm"), reason="requires Helm")
@pytest.mark.parametrize("upgrade", [False, True])
def test_scaler_owns_replicas_after_install(upgrade):
    command = [
        "helm",
        "template",
        "verify",
        str(CHART),
        "--show-only",
        "templates/parse.yaml",
        "--set",
        "existingSecret=app,images.api.repository=api,parser.enabled=true,"
        "parser.onDemand.enabled=true,parser.onDemand.scalerSecret=metric,host=app.example.test,"
        "objectStore.endpoint=https://store.example.test,objectStore.bucket=docs",
    ]
    if upgrade:
        command.append("--is-upgrade")
    objects = yaml.safe_load_all(subprocess.check_output(command))
    specs = {resource["kind"]: resource["spec"] for resource in objects}
    assert specs["Deployment"].get("replicas") == (None if upgrade else 0)
    scaler = specs["ScaledObject"]
    assert (scaler["minReplicaCount"], scaler["maxReplicaCount"]) == (0, 1)
    assert scaler["triggers"][0]["metadata"]["query"] == "SELECT demand FROM public.octryx_parse_demand"


@requires_postgres
def test_demand_on_migrated_database(tmp_path):
    with migrated_database("postgresql", tmp_path) as database:
        asyncio.run(_verify(database.url))


async def _verify(url):
    engine = create_async_engine(url)
    try:
        async with engine.connect() as connection:
            execute = connection.exec_driver_sql
            ddl = (CHART / "templates/_parse-demand.sql.tpl").read_text()
            for statement in ddl.split(";"):
                if statement.strip():
                    await execute(statement)
            await execute("SET LOCAL TIME ZONE 'Pacific/Auckland'")
            await execute("CREATE SCHEMA checks")
            await execute(
                "CREATE TABLE checks.knowledge_projection_outbox AS SELECT operation, state, "
                "next_attempt_at, revision_id FROM public.knowledge_projection_outbox WHERE false"
            )
            await execute(
                "CREATE TABLE checks.knowledge_parse_tasks AS SELECT revision_id "
                "FROM public.knowledge_parse_tasks WHERE false"
            )
            view = ddl.replace("public.", "checks.")
            for statement in view.split(";"):
                if statement.strip():
                    await execute(statement)
            for state, delay, task, expected in [
                ("pending", 3600, False, 0),
                ("pending", 0, False, 1),
                ("pending", -1, False, 1),
                ("claimed", 60, False, 1),
                ("claimed", -1, True, 1),
                ("pending", 10, True, 1),
                ("dead_letter", -1, True, 0),
                ("applied", -1, True, 0),
            ]:
                await execute("TRUNCATE checks.knowledge_projection_outbox, checks.knowledge_parse_tasks")
                await execute(
                    "INSERT INTO checks.knowledge_projection_outbox VALUES "
                    "('parse_revision', $1, timezone('UTC', CURRENT_TIMESTAMP) + $2 * interval '1 second', "
                    "gen_random_uuid()), ('index_revision', 'pending', timestamp '2000-01-01', gen_random_uuid())",
                    (state, delay),
                )
                await execute(
                    "INSERT INTO checks.knowledge_parse_tasks SELECT revision_id "
                    "FROM checks.knowledge_projection_outbox WHERE operation = 'index_revision'"
                )
                if task:
                    await execute(
                        "INSERT INTO checks.knowledge_parse_tasks SELECT revision_id "
                        "FROM checks.knowledge_projection_outbox WHERE operation = 'parse_revision'"
                    )
                assert (await execute("SELECT demand FROM checks.octryx_parse_demand")).scalar_one() == expected
    finally:
        await engine.dispose()
