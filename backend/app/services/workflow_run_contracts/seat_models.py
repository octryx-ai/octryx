"""Model classes and installation defaults for seat selection and configuration validation."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

MAX_MODEL_CHARS = 120


@lru_cache(maxsize=1)
def model_settings() -> dict[str, Any]:
    return json.loads(Path(__file__).with_name("seat_models.json").read_text(encoding="utf-8"))


def classes() -> tuple[str, ...]:
    return tuple(model_settings()["classes"])
