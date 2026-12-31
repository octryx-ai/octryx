"""Wait for the PostgreSQL TCP listener before starting the migration."""

from pathlib import Path

import yaml


def test_compose_ignores_the_temporary_socket_only_server():
    compose = Path(__file__).resolve().parents[3] / "docker-compose.yml"
    services = yaml.safe_load(compose.read_text())["services"]
    check = services["postgres"]["healthcheck"]["test"]
    assert check[:2] == ["CMD", "pg_isready"]
    assert check[check.index("-h") + 1] == "127.0.0.1"
    assert services["migrate"]["depends_on"]["postgres"]["condition"] == "service_healthy"
