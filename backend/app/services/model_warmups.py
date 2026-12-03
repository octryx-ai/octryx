"""Models the API loads once at startup, in the background: the knowledge embedder and the named-entity models."""

from __future__ import annotations

import asyncio

from .content_detection.ner import installed_languages, warm
from .knowledge.embedding.warmup import start_embedder_warmup


def start_model_warmups() -> list[asyncio.Task]:
    tasks: list[asyncio.Task] = [start_embedder_warmup()]
    if installed_languages():
        tasks.append(asyncio.get_running_loop().create_task(asyncio.to_thread(warm), name="content-ner-warmup"))
    return tasks


__all__ = ["start_model_warmups"]
