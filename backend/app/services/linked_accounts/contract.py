"""The platforms a user links an account on: those the installed connector packs offer."""

from __future__ import annotations

import re

from app.connector_registry import provider_modules

from .offer import ACCOUNT_ID, USERNAME, Platform, composed

# A stored platform key that a core consumer still names (workflow_runs/platform/bitbucket_cloud.py). It offers
# nothing by itself: only ``PLATFORMS`` does.
ATLASSIAN = "atlassian"

_USERNAME = re.compile(r"^[^\s/\\]{1,255}$")

STATUS_UNVERIFIED = "unverified"
STATUS_VERIFIED = "verified"
STATUS_FAILED = "failed"

PLATFORMS: dict[str, Platform] = composed(
    offer
    for module in provider_modules("accounts", point="connections.accounts").values()
    for offer in module.PLATFORMS
)


class LinkedAccountError(Exception):
    def __init__(self, code: str, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def platform(key: str) -> Platform:
    found = PLATFORMS.get(str(key or "").strip().lower())
    if found is None:
        raise LinkedAccountError(
            "unknown_platform",
            f"Accounts are linked on: {', '.join(PLATFORMS)}." if PLATFORMS
            else "No installed connector offers linked accounts.", 404)
    return found


def _listed(texts: list[str]) -> str:
    return " or ".join(part for part in (", ".join(texts[:-1]), texts[-1]) if part)


def normalized_identifier(spec: Platform, value: str) -> str:
    text = str(value or "").strip()
    if spec.identifier == ACCOUNT_ID:
        if not any(re.fullmatch(form.pattern, text) for form in spec.id_forms):
            forms = _listed([form.text for form in spec.id_forms])
            raise LinkedAccountError("invalid_account_id", f"{spec.id_name} is {forms}{spec.id_hint}.")
        return text
    if not _USERNAME.fullmatch(text):
        raise LinkedAccountError("invalid_username", f"A {spec.label} username has no spaces or slashes.")
    return text


__all__ = ["ACCOUNT_ID", "ATLASSIAN", "LinkedAccountError", "PLATFORMS", "Platform", "STATUS_FAILED",
           "STATUS_UNVERIFIED", "STATUS_VERIFIED", "USERNAME", "normalized_identifier", "platform"]
