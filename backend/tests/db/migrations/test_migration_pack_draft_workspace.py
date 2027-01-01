from __future__ import annotations

from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from sqlalchemy import inspect
from sqlalchemy.engine import Connection
from sqlalchemy.exc import DBAPIError

from app.models import EngineeringKnowledgePackVersion
from app.services.engineering_knowledge.pack_access import PackActor, visible_versions
from tests.alembic_model_parity_support import DIALECTS, ScratchDatabase
from tests.support.alembic_upgrade_support import insert_row, upgraded_database

USER = "user-0001"

REVISION, PREVIOUS_REVISION = "a0033pack_draft_workspace", "a0032agent_chain_owner"
TABLE = "engineering_knowledge_pack_versions"
STATUSES = {"version-draft": "draft", "version-published": "published"}


def _seed(connection: Connection) -> None:
    insert_row(connection, "engineering_knowledge_packs", id="pack-0001", key="java-21-to-25", name="Java",
               stack_key="java", lifecycle_status="active", is_active=True)
    for number, (version_id, status) in enumerate(STATUSES.items(), start=1):
        insert_row(connection, TABLE, id=version_id, pack_id="pack-0001", version=number, status=status,
                   quality_status="passed", notes=f"notes of {status}")


def _rows(connection: Connection, columns: str) -> list[tuple]:
    return [tuple(row) for row in connection.execute(sa.text(f"SELECT {columns} FROM {TABLE} ORDER BY version"))]


def _columns(connection: Connection) -> set[str]:
    return {column["name"] for column in inspect(connection).get_columns(TABLE)}


@pytest.fixture(params=DIALECTS)
def upgraded(request: pytest.FixtureRequest, tmp_path) -> Iterator[ScratchDatabase]:
    with upgraded_database(request.param, tmp_path, _seed, revision=PREVIOUS_REVISION) as database:
        yield database


def test_older_versions_keep_their_content_and_name_no_workspace(upgraded: ScratchDatabase) -> None:
    rows = upgraded.run(lambda connection: _rows(connection, "id, status, quality_status, notes, origin_workspace_id"))
    assert rows == [(version_id, status, "passed", f"notes of {status}", None)
                    for version_id, status in STATUSES.items()]


def test_the_downgrade_removes_only_the_new_column(upgraded: ScratchDatabase, monkeypatch) -> None:
    before = upgraded.run(_columns)
    upgraded.migrate(monkeypatch, revision=PREVIOUS_REVISION, down=True)
    assert before - upgraded.run(_columns) == {"origin_workspace_id"}
    assert upgraded.run(lambda connection: _rows(connection, "id, status")) == list(STATUSES.items())
    upgraded.migrate(monkeypatch, revision=REVISION)
    assert upgraded.run(_columns) == before


def _own_draft(connection: Connection) -> None:
    insert_row(connection, "users", id=USER, username="demo-owner", email="owner@example.invalid",
               password_hash="synthetic", auth_source="local", account_type="human")
    insert_row(connection, TABLE, id="version-own", pack_id="pack-0001", version=3, status="draft",
               quality_status="passed", created_by_user_id=USER, origin_workspace_id="workspace-home")


def _visible_from(connection: Connection, workspace_id: str) -> list[str]:
    actor = PackActor(user_id=USER, workspace_id=workspace_id)
    return list(connection.scalars(sa.select(EngineeringKnowledgePackVersion.id).where(
        EngineeringKnowledgePackVersion.status == "draft", visible_versions(actor))))


def test_a_refused_downgrade_keeps_the_draft_inside_its_workspace(upgraded: ScratchDatabase, monkeypatch) -> None:
    upgraded.run(_own_draft)
    with pytest.raises((RuntimeError, DBAPIError), match="Downgrade refused"):
        upgraded.migrate(monkeypatch, revision=PREVIOUS_REVISION, down=True)
    upgraded.migrate(monkeypatch)
    assert upgraded.run(lambda connection: _visible_from(connection, "workspace-home")) == ["version-own"]
    assert upgraded.run(lambda connection: _visible_from(connection, "workspace-other")) == []
