"""The name a person reads for a connector, on its connection page and on an approval card."""

from __future__ import annotations

import re

from .provider_metadata import policy_map

CONNECTOR_LABELS = {
    "incident_management": "incident management",
    "teams": "Teams",
    **policy_map("LABELS"),
}


def connector_label(connector: str) -> str:
    code = str(connector or "").strip()
    return CONNECTOR_LABELS.get(code.lower()) or re.sub(r"[_\-]+", " ", code).strip().title()


__all__ = ["CONNECTOR_LABELS", "connector_label"]
