from __future__ import annotations

from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from tests.alembic_model_parity_support import DIALECTS, ScratchDatabase, alembic_version, head_revision
from tests.support.alembic_upgrade_support import insert_row, upgraded_database

PREVIOUS_REVISION = "a0027worker_delegations_dropped"
WORKSPACE = "workspace-0001"


def _seed(connection: Connection) -> None:
    insert_row(connection, "projects", id=WORKSPACE, name="demo-shop", source_type="local", is_system=False,
               access_mode="team")


def _settings(connection: Connection) -> list[object]:
    return list(connection.execute(sa.text("SELECT workspace_id FROM workspace_content_ner")).scalars())


@pytest.fixture(scope="module", params=DIALECTS)
def upgraded(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Iterator[ScratchDatabase]:
    with upgraded_database(request.param, tmp_path_factory.mktemp("upgrade-content-ner"), _seed,
                           revision=PREVIOUS_REVISION) as database:
        yield database


def test_the_upgrade_reaches_head(upgraded: ScratchDatabase) -> None:
    assert upgraded.run(alembic_version) == head_revision()


def test_an_existing_workspace_has_no_named_entity_languages(upgraded: ScratchDatabase) -> None:
    assert upgraded.run(_settings) == []
