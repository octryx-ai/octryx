from __future__ import annotations

from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from sqlalchemy import inspect
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError

from tests.alembic_model_parity_support import DIALECTS, ScratchDatabase, schema_drift
from tests.support.alembic_upgrade_support import insert_row, upgraded_database

PREVIOUS_REVISION = "a0034integration_catalog"
TABLE = "knowledge_answer_corrections"
USER, WORKSPACE, SESSION, MESSAGE = "user-0001", "workspace-0001", "session-0001", "message-0001"


def _seed(connection: Connection) -> None:
    insert_row(connection, "users", id=USER, username="demo-owner", email="owner@example.invalid",
               password_hash="synthetic", auth_source="local", account_type="human")
    insert_row(connection, "projects", id=WORKSPACE, name="demo", source_type="local", is_system=False,
               access_mode="team")
    insert_row(connection, "sessions", id=SESSION, user_id=USER, project_id=WORKSPACE, sub_agent_depth=0,
               recovery_policy="manual_resume", origin="chat")
    insert_row(connection, "messages", id=MESSAGE, session_id=SESSION, role="assistant", content="A generic answer.")


def _correction(
    connection: Connection, correction_id: str, *, state: str = "draft", fingerprint: str = "c", **extra: str
) -> None:
    insert_row(connection, TABLE, id=correction_id, project_id=WORKSPACE, message_id=MESSAGE, user_id=USER,
               quote="A generic answer", correction="A better answer", evidence_key=f"{'a' * 32}:1",
               answer_hash="b" * 64, fingerprint=fingerprint * 64, state=state, created_at=sa.func.now(),
               **extra)


@pytest.fixture(params=DIALECTS)
def upgraded(request: pytest.FixtureRequest, tmp_path) -> Iterator[ScratchDatabase]:
    with upgraded_database(request.param, tmp_path, _seed, revision=PREVIOUS_REVISION) as database:
        yield database


def test_the_upgrade_matches_the_model(upgraded: ScratchDatabase) -> None:
    assert [key for key in upgraded.run(schema_drift) if TABLE in key or "knowledge_verifications" in key] == []


def test_equal_corrections_and_unknown_states_are_refused(upgraded: ScratchDatabase) -> None:
    upgraded.run(lambda connection: _correction(connection, "correction-0001"))
    with pytest.raises(IntegrityError):
        upgraded.run(lambda connection: _correction(connection, "correction-0002"))
    with pytest.raises(IntegrityError):
        upgraded.run(lambda connection: _correction(connection, "correction-0003", state="other", fingerprint="d"))


def test_the_category_defaults_to_other_and_unknown_ones_are_refused(upgraded: ScratchDatabase) -> None:
    upgraded.run(lambda connection: _correction(connection, "correction-0001"))
    stored = upgraded.run(lambda connection: connection.scalar(sa.text(f"SELECT category FROM {TABLE}")))
    assert stored == "other"
    with pytest.raises(IntegrityError):
        upgraded.run(lambda connection: _correction(connection, "correction-0002", fingerprint="d", category="tone"))


def test_a_correction_goes_with_its_workspace_message_and_author(upgraded: ScratchDatabase) -> None:
    rules = upgraded.run(lambda connection: {
        key["constrained_columns"][0]: (key["referred_table"], key["options"].get("ondelete"))
        for key in inspect(connection).get_foreign_keys(TABLE)})
    assert rules == {"project_id": ("projects", "CASCADE"), "message_id": ("messages", "CASCADE"),
                     "user_id": ("users", "CASCADE")}
