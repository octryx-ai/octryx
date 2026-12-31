"""The stored branding of the Instance: the name and logo the chat shows, and their built-in defaults."""

import json
import logging
from pathlib import Path

from fastapi import HTTPException

from ...services.branding_feature_policy import branding_enabled, require_branding_enabled
from .svg import sanitize_logo_svg

__all__ = ["load_branding_config", "save_branding_config"]

logger = logging.getLogger(__name__)
root_logger = logging.getLogger()

_BRANDING_DATA_FILE = Path(__file__).resolve().parents[5] / "data" / "branding.json"
_DEFAULT_BRANDING = {
    "app_name": "Octryx",
    "logo_url": "/chat/static/chat/message-logo.svg",
    "logo_svg": "",
}


def _log(level: int, message: str, *, exc_info: bool = False) -> None:
    logger.log(level, message, _BRANDING_DATA_FILE, exc_info=exc_info)
    if logger.disabled or not logger.propagate:
        root_logger.log(level, message, _BRANDING_DATA_FILE, exc_info=exc_info)


def load_branding_config() -> dict:
    # Feature off: the built-in defaults; any stored branding stays on disk unapplied.
    if not branding_enabled():
        return {**_DEFAULT_BRANDING, "enabled": False}
    return {**_load_stored_branding_config(), "enabled": True}


def _stored_logo_svg(data: dict) -> str:
    try:
        return sanitize_logo_svg(str(data.get("logo_svg") or ""))
    except ValueError:
        _log(logging.WARNING, "Dropping unsafe inline SVG branding from %s")
        return ""


def _load_stored_branding_config() -> dict:
    try:
        if _BRANDING_DATA_FILE.exists():
            data = json.loads(_BRANDING_DATA_FILE.read_text())
            logo_url = str(data.get("logo_url", _DEFAULT_BRANDING["logo_url"])).strip()
            logo_svg = _stored_logo_svg(data)
            return {
                "app_name": str(data.get("app_name") or _DEFAULT_BRANDING["app_name"]),
                "logo_url": logo_url,
                "logo_svg": "" if logo_url else logo_svg,
            }
    except Exception:
        # A damaged branding file never keeps the chat from opening: it shows the plain name instead.
        _log(logging.ERROR, "Failed to load branding config from %s", exc_info=True)
    return {"app_name": "Octryx", "logo_url": "", "logo_svg": ""}


def save_branding_config(config: dict) -> dict:
    require_branding_enabled()
    try:
        logo_svg = sanitize_logo_svg(str(config.get("logo_svg") or ""))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    logo_url = str(config.get("logo_url") or "").strip()
    payload = {
        "app_name": str(config.get("app_name") or "Octryx").strip() or "Octryx",
        "logo_url": logo_url,
        "logo_svg": "" if logo_url else logo_svg,
    }
    _BRANDING_DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    _BRANDING_DATA_FILE.write_text(json.dumps(payload, indent=2))
    return {**payload, "enabled": True}
