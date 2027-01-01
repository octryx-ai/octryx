"""Examination steps that run the named-entity detectors leave the event loop for a small per-process worker pool."""

from __future__ import annotations

import asyncio
import contextvars
import functools
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import TypeVar

from ..content_detection.scanner import DetectorSet
from ..content_detection.vocabulary import NER_DETECTOR_IDS
from ..content_handling.plan import HandlingPlan

# Two workers: model inference holds a core for seconds, and a third caller waits rather than slowing all of them.
_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="content-ner")
Result = TypeVar("Result")


def plan_detectors(plan: HandlingPlan, builtin: frozenset[str]) -> DetectorSet:
    return DetectorSet(builtin=builtin, ner_languages=plan.ner_languages)


async def examined(plan: HandlingPlan, step: Callable[..., Result], *args: object) -> Result:
    if not plan.acting & NER_DETECTOR_IDS:
        return step(*args)
    context = contextvars.copy_context()
    return await asyncio.get_running_loop().run_in_executor(_POOL, context.run, functools.partial(step, *args))


__all__ = ["examined", "plan_detectors"]
