"""Exercise first-run validation without starting containers or contacting a model."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def check(tmp_path):
    if not shutil.which("docker") or subprocess.run(["docker", "compose", "version"], capture_output=True).returncode:
        pytest.skip("Docker Compose CLI required")
    (tmp_path / "scripts").mkdir()
    shutil.copy(ROOT / "scripts/start-team.sh", tmp_path / "scripts")
    shutil.copy(ROOT / "docker-compose.yml", tmp_path)

    def run(settings):
        path = tmp_path / ".env"
        path.write_text(settings)
        result = subprocess.run(
            ["bash", "scripts/start-team.sh", "--check"],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            env={key: os.environ[key] for key in ("HOME", "PATH", "DOCKER_CONFIG") if key in os.environ},
        )
        assert path.read_text() == settings
        assert "hidden-value" not in result.stdout + result.stderr
        return result

    return run


@pytest.mark.parametrize("provider", ["anthropic", "openrouter", "openai", "bedrock", "unsupported"])
def test_incomplete_settings_stop_before_build(check, provider):
    result = check(f"LLM_PROVIDER={provider}\nAGENT_DEFAULT_MODEL=hidden-value\n")
    assert result.returncode != 0
    assert ("AWS_" if provider == "bedrock" else "LLM_") in result.stderr


def test_custom_endpoint_can_run_without_a_key(check):
    settings = "LLM_PROVIDER=openai\nAGENT_DEFAULT_MODEL=local\nLLM_ENDPOINT_URL=http://model:8080/v1\n"
    assert check(settings).returncode == 0
    assert check(settings.replace("model:8080", "localhost:8080")).returncode != 0
    assert check(settings.replace("model:8080", "user:hidden-value@model:8080")).returncode != 0


def test_hosted_access_is_never_printed(check):
    result = check("LLM_PROVIDER=anthropic\nAGENT_DEFAULT_MODEL=chat\nLLM_API_KEY=hidden-value\n")
    assert result.returncode == 0


@pytest.mark.parametrize("port", ["0", "65536", "1-20", "not-a-port"])
def test_port_must_be_a_single_local_tcp_port(check, port):
    result = check(f"LLM_PROVIDER=openai\nAGENT_DEFAULT_MODEL=chat\nLLM_API_KEY=hidden-value\nOCTRYX_PORT={port}\n")
    assert result.returncode != 0


def test_no_profiles_or_unattended_admin_credentials(check):
    settings = "LLM_PROVIDER=openrouter\nAGENT_DEFAULT_MODEL=provider/model\nLLM_API_KEY=hidden-value\n"
    assert check(settings).returncode == 0
    for option in ("COMPOSE_PROFILES=ollama", "ADMIN_DEFAULT_PASSWORD=hidden-value"):
        assert check(settings + option + "\n").returncode != 0
