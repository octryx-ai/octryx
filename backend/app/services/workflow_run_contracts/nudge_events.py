"""Which run events change a person's attention queue; ``attention_nudges`` delivers them."""

from __future__ import annotations

import json
from pathlib import Path

NUDGE_EVENT_KINDS: frozenset[str] = frozenset(
    json.loads((Path(__file__).with_name("nudge_events.json")).read_text(encoding="utf-8"))["kinds"])

__all__ = ["NUDGE_EVENT_KINDS"]
