from __future__ import annotations

from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from tests.alembic_model_parity_support import DIALECTS, ScratchDatabase, alembic_version, head_revision
from tests.support.alembic_upgrade_support import insert_row, upgraded_database

PREVIOUS_REVISION = "a0023clearance_withdrawn"


def _seed(connection: Connection) -> None:
    # An admin's own policy for one of the two types is kept; only the missing one gets the default.
    insert_row(connection, "retention_policies", id="policy-0001", entity_type="team_facts", ttl_days=30,
               action="delete", is_active=True)


def _policies(connection: Connection) -> dict[str, int]:
    rows = connection.execute(sa.text("SELECT entity_type, ttl_days FROM retention_policies WHERE entity_type IN "
                                      "('team_facts', 'outcome_facts')")).all()
    return {entity: int(ttl) for entity, ttl in rows}


def _tables(connection: Connection) -> set[str]:
    return set(sa.inspect(connection).get_table_names()) & {"team_facts_daily", "outcome_facts_daily", "team_facts_salts"}


@pytest.fixture(scope="module", params=DIALECTS)
def upgraded(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Iterator[ScratchDatabase]:
    with upgraded_database(request.param, tmp_path_factory.mktemp("upgrade-team-facts"), _seed,
                           revision=PREVIOUS_REVISION) as database:
        yield database


def test_the_upgrade_reaches_head(upgraded: ScratchDatabase) -> None:
    assert upgraded.run(alembic_version) == head_revision()


def test_both_fact_tables_exist_and_retention_defaults_only_where_no_policy_was_set(upgraded: ScratchDatabase) -> None:
    assert upgraded.run(_tables) == {"team_facts_daily", "outcome_facts_daily", "team_facts_salts"}
    assert upgraded.run(_policies) == {"team_facts": 30, "outcome_facts": 180}
