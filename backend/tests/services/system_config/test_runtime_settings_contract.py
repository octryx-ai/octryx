"""The complete runtime settings payload: every key with its default, and how stored values are normalized."""

from __future__ import annotations

import json

import pytest

from app.models import SystemConfig
from app.services.system_config import constants as keys
from app.services.system_config import get_agent_default_model, get_agent_runtime_settings

EXPECTED_DEFAULTS = {
    "approx_chars_per_token": keys.DEFAULT_APPROX_CHARS_PER_TOKEN,
    "trace_max_string": keys.DEFAULT_TRACE_MAX_STRING,
    "trace_max_list_items": keys.DEFAULT_TRACE_MAX_LIST_ITEMS,
    "trace_max_dict_items": keys.DEFAULT_TRACE_MAX_DICT_ITEMS,
    "saved_script_max_output_chars": keys.DEFAULT_SAVED_SCRIPT_MAX_OUTPUT_CHARS,
    "runtime_request_timeout_seconds": keys.DEFAULT_RUNTIME_REQUEST_TIMEOUT_SECONDS,
    "auth_oidc_only": False,
    "runtime_unreachable_retry_max_retries": 2,
    "runtime_unreachable_retry_pause_seconds": 3,
    "runtime_fallback_mode": "",
    "agent_session_cost_limit_usd": 50.0,
    "agent_request_cost_limit_usd": 10.0,
    "security_review_model": "",
    "execution_runtime_provider": "host",
    "execution_runtime_docker_image": "python:3.11-slim",
    "execution_runtime_docker_network_mode": "none",
    "execution_runtime_allow_host_fallback": False,
    "execution_runtime_sandbox_mode": "compat",
    "execution_runtime_docker_memory_mb": 512,
    "execution_runtime_docker_pids_limit": 256,
    "session_workspace_base_dir": "",
    "session_workspace_max_age_hours": 24,
    "session_workspace_storage_backend": "disabled",
    "session_workspace_storage_bucket": "",
    "session_workspace_storage_prefix": "",
    "session_workspace_sync_excluded_dirs": "",
    "session_workspace_sync_default_excluded_dirs": [
        ".git", ".mypy_cache", ".next", ".pytest_cache", ".ruff_cache", ".venv", "__pycache__", "build", "dist",
        "node_modules", "target", "venv",
    ],
    "session_workspace_sync_excluded_globs": "",
    "session_workspace_sync_default_excluded_globs": ["*.pyc", ".DS_Store"],
    "session_workspace_sync_max_file_size_bytes": 0,
    "session_workspace_sync_max_file_count": 5000,
    "llm_security_analyzer_timeout_seconds": 8,
    "llm_security_analyzer_review_threshold": 40,
    "llm_security_analyzer_deny_threshold": 80,
    "security_analyzer_chain": ["exec_policy", "secret_access", "command_guardrail"],
    "artifact_store_backend": "filesystem",
    "artifact_store_bucket": "",
    "artifact_store_prefix": "",
    "artifact_store_s3_region": "",
    "artifact_store_s3_endpoint_url": "",
    "allow_seat_generation": True,
}


async def _settings(db, **stored: str) -> dict:
    for name, value in stored.items():
        db.add(SystemConfig(key=getattr(keys, name), value=value))
    await db.commit()
    return await get_agent_runtime_settings(db)


@pytest.mark.asyncio
async def test_without_stored_values_every_setting_has_its_default(db):
    settings = await _settings(db)

    assert isinstance(settings.pop("office_template_library"), list)
    assert settings.pop("agent_default_model") == await get_agent_default_model(db)
    assert settings == EXPECTED_DEFAULTS


@pytest.mark.asyncio
async def test_hard_sandbox_never_falls_back_to_the_host(db):
    settings = await _settings(
        db,
        AGENT_EXECUTION_RUNTIME_SANDBOX_MODE_KEY=" HARD ",
        AGENT_EXECUTION_RUNTIME_ALLOW_HOST_FALLBACK_KEY="true",
    )

    assert settings["execution_runtime_sandbox_mode"] == "hard"
    assert settings["execution_runtime_allow_host_fallback"] is False


@pytest.mark.asyncio
async def test_an_empty_execution_value_stays_visible_instead_of_becoming_the_default(db):
    settings = await _settings(
        db,
        AGENT_EXECUTION_RUNTIME_PROVIDER_KEY="",
        AGENT_EXECUTION_RUNTIME_DOCKER_NETWORK_MODE_KEY=" ",
        AGENT_EXECUTION_RUNTIME_SANDBOX_MODE_KEY="",
    )

    assert settings["execution_runtime_provider"] == ""
    assert settings["execution_runtime_docker_network_mode"] == ""
    assert settings["execution_runtime_sandbox_mode"] == ""


@pytest.mark.asyncio
async def test_stored_values_are_bounded_and_normalized(db):
    settings = await _settings(
        db,
        AGENT_EXECUTION_RUNTIME_DOCKER_MEMORY_MB_KEY="1",
        AGENT_SESSION_COST_LIMIT_USD_KEY="-5",
        AGENT_SESSION_WORKSPACE_STORAGE_BACKEND_KEY="S3",
        AGENT_SESSION_WORKSPACE_STORAGE_PREFIX_KEY="team\\files/",
        AGENT_SESSION_WORKSPACE_SYNC_MAX_FILE_COUNT_KEY="999999999",
        AGENT_RUNTIME_FALLBACK_MODE_KEY=" unknown-mode ",
        ARTIFACT_STORE_PREFIX_KEY="/artifacts/",
    )

    assert settings["execution_runtime_docker_memory_mb"] == 128
    assert settings["agent_session_cost_limit_usd"] == 0.0
    assert settings["session_workspace_storage_backend"] == "s3"
    assert settings["session_workspace_storage_prefix"] == "team/files"
    assert settings["session_workspace_sync_max_file_count"] == 100000
    assert settings["runtime_fallback_mode"] == "unknown-mode"
    assert settings["artifact_store_prefix"] == "artifacts"


@pytest.mark.parametrize("stored", ["not json", '{"a": 1}', "[]", '[" "]'])
@pytest.mark.asyncio
async def test_an_unusable_analyzer_chain_keeps_the_default_chain(db, stored):
    settings = await _settings(db, AGENT_SECURITY_ANALYZER_CHAIN_KEY=stored)

    assert settings["security_analyzer_chain"] == keys.DEFAULT_SECURITY_ANALYZER_CHAIN


@pytest.mark.asyncio
async def test_a_stored_office_template_is_part_of_the_library(db):
    settings = await _settings(
        db, AGENT_OFFICE_TEMPLATE_LIBRARY_KEY=json.dumps([{"path": "/templates/Q1 Deck.potx", "is_default": True}])
    )

    entry = next(item for item in settings["office_template_library"] if item["key"] == "q1-deck")
    assert (entry["doc_type"], entry["is_default"]) == ("pptx", True)
