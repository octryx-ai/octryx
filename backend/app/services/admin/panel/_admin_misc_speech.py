"""The STT providers of the speech settings: their masked view and the secret fields each one stores."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

_MASK = "••••••••"
_SETTINGS_VIEW = "admin.speech_settings"


def _active_stt_provider(whisper_url: Any, aws_key: Any, azure_key: Any, openai_key: Any) -> Any:
    if whisper_url:
        return "local_whisper"
    if aws_key:
        return "aws_transcribe"
    if azure_key:
        return "azure_speech"
    if openai_key:
        return "openai_whisper"
    return None


async def _url_provider_config(stt: Callable[[str], Any], prefix: str, base_url: Any, *, default_model: str) -> dict:
    return {
        "configured": bool(base_url),
        "base_url": base_url or "",
        "api_key": _MASK if await stt(f"{prefix}_api_key") else "",
        "model": await stt(f"{prefix}_model") or default_model,
        "endpoint_path": await stt(f"{prefix}_endpoint_path") or "/v1/audio/transcriptions",
    }


async def _aws_transcribe_config(stt: Callable[[str], Any], aws_key: Any) -> dict:
    return {
        "configured": bool(aws_key),
        "access_key_id": _MASK if aws_key else "",
        "secret_access_key": _MASK if await stt("aws_secret_access_key") else "",
        "region": await stt("aws_region") or "eu-central-1",
        "language_code": await stt("aws_language_code") or "",
        "enable_diarization": (await stt("aws_enable_diarization") or "true") != "false",
    }


async def _azure_speech_config(stt: Callable[[str], Any], azure_key: Any) -> dict:
    return {
        "configured": bool(azure_key),
        "subscription_key": _MASK if azure_key else "",
        "region": await stt("azure_region") or "westeurope",
        "language": await stt("azure_language") or "",
        "enable_diarization": (await stt("azure_enable_diarization") or "true") != "false",
    }


# Secret field names per STT provider: (payload key, stored field name), queued in this order.
_STT_PROVIDER_FIELDS = (
    (
        "local_whisper",
        (
            ("base_url", "whisper_base_url"),
            ("api_key", "whisper_api_key"),
            ("model", "whisper_model"),
            ("endpoint_path", "whisper_endpoint_path"),
        ),
        None,
    ),
    (
        "aws_transcribe",
        (
            ("access_key_id", "aws_access_key_id"),
            ("secret_access_key", "aws_secret_access_key"),
            ("region", "aws_region"),
            ("language_code", "aws_language_code"),
        ),
        "aws_enable_diarization",
    ),
    (
        "azure_speech",
        (
            ("subscription_key", "azure_subscription_key"),
            ("region", "azure_region"),
            ("language", "azure_language"),
        ),
        "azure_enable_diarization",
    ),
    ("openai_whisper", (("api_key", "openai_api_key"),), None),
)


def _collect_save(provider_data, src_key, field_name, tool_name, set_func, db, saves_list):
    value = provider_data.get(src_key, "")
    if value and not str(value).startswith("••"):
        saves_list.append(
            set_func(db, tool_name=tool_name, field_name=field_name, project_id=None, value=str(value))
        )
