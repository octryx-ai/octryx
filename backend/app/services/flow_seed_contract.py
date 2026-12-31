"""How a shipped workflow version is recognised: the seed marker and the digest of the definition it was seeded with."""

from __future__ import annotations

import json
from hashlib import sha256
from typing import Any

# ``runtime_settings["seed"]`` of a shipped workflow; ``seed_digest`` beside it is the digest below.
SEED_MARKER = "phased_workflows"


def definition_digest(definition: Any) -> str:
    return "sha256:" + sha256(json.dumps(definition, sort_keys=True).encode("utf-8")).hexdigest()


__all__ = ["SEED_MARKER", "definition_digest"]
