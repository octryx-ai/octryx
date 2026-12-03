from __future__ import annotations

from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from tests.alembic_model_parity_support import DIALECTS, ScratchDatabase, alembic_version, head_revision
from tests.support.alembic_upgrade_support import insert_row, upgraded_database

PREVIOUS_REVISION = "a0022flow_post_targets"
PROVIDER, MODEL = "provider-0001", "model-0001"


def _seed(connection: Connection) -> None:
    insert_row(connection, "llm_providers", id=PROVIDER, name="demo-provider", driver="litellm_gateway",
               display_name="Demo", is_active=True)
    insert_row(connection, "llm_models", id=MODEL, provider_id=PROVIDER, model_id="demo-model", is_active=True,
               cleared_up_to=None)


def _withdrawn(connection: Connection) -> object:
    return connection.execute(sa.text("SELECT clearance_withdrawn FROM llm_models WHERE id = :id"),
                              {"id": MODEL}).scalar_one()


@pytest.fixture(scope="module", params=DIALECTS)
def upgraded(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Iterator[ScratchDatabase]:
    with upgraded_database(request.param, tmp_path_factory.mktemp("upgrade-clearance-withdrawn"), _seed,
                           revision=PREVIOUS_REVISION) as database:
        yield database


def test_the_upgrade_reaches_head(upgraded: ScratchDatabase) -> None:
    assert upgraded.run(alembic_version) == head_revision()


def test_an_existing_uncleared_model_is_not_marked_withdrawn(upgraded: ScratchDatabase) -> None:
    assert not upgraded.run(_withdrawn)
