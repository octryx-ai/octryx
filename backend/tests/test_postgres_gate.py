import pytest

from tests.support.postgres_env import postgres_requirement


@pytest.mark.parametrize("name", ["POSTGRES_URL", "LEDGER_POSTGRES_URL"])
def test_disposable_database_enables_the_required_suite(monkeypatch, name):
    monkeypatch.delenv("OCTRYX_TEST_REQUIRE_POSTGRES", raising=False)
    monkeypatch.delenv("OCTRYX_TEST_" + name, raising=False)
    assert postgres_requirement(name).name == "skipif"
    monkeypatch.setenv("OCTRYX_TEST_" + name, "configured")
    assert postgres_requirement(name).name == "postgres"


def test_mandatory_postgres_run_rejects_missing_configuration(monkeypatch):
    monkeypatch.setenv("OCTRYX_TEST_REQUIRE_POSTGRES", "1")
    monkeypatch.delenv("OCTRYX_TEST_LEDGER_POSTGRES_URL", raising=False)
    with pytest.raises(pytest.UsageError, match="LEDGER_POSTGRES_URL"):
        postgres_requirement("LEDGER_POSTGRES_URL")
