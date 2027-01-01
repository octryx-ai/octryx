"""Process only sandbox conversions. KEDA owns pod lifetime, the outbox owns retries."""

import asyncio
import logging
import os
import signal
import sys
import uuid
from collections.abc import Sequence

from .db.core import async_engine, async_session_factory
from .db.schema_readiness import hold_ready_schema
from .services.data_access import platform_maintenance
from .services.knowledge.projection.projector import EvidenceProjector
from .services.knowledge.runtime import get_evidence_runtime

WAIT_FOR_SCHEMA = "--wait-for-schema"
IDLE_SECONDS = 3


async def _pause(stopping: asyncio.Event) -> None:
    try:
        await asyncio.wait_for(stopping.wait(), IDLE_SECONDS)
    except TimeoutError:
        pass


async def _wait_for_schema(stopping: asyncio.Event) -> None:
    while not stopping.is_set():
        async with hold_ready_schema(async_engine) as ready:
            if ready:
                return
        await _pause(stopping)
    raise SystemExit(1)  # an interrupted wait must not let the pod's containers start


async def main(arguments: Sequence[str] = ()) -> None:
    if os.environ.get("OCTRYX_PROJECTION_ROLE") != "parse":
        raise RuntimeError("Expected an isolated parser worker")
    if list(arguments) not in ([], [WAIT_FOR_SCHEMA]):
        raise RuntimeError("Unknown parser worker arguments")
    stopping = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stopping.set)
    if arguments:
        await _wait_for_schema(stopping)
        return
    runtime = get_evidence_runtime()
    if runtime.parser is None:
        raise RuntimeError("Parser not configured")
    projector = EvidenceProjector(runtime)
    async with platform_maintenance("Process pending document conversions from the Workspace outbox"):
        worker = f"parse:{uuid.uuid4().hex}"
        while not stopping.is_set():
            try:
                # Wait for the colocated sandbox before spending a processing attempt.
                _, writer = await asyncio.wait_for(
                    asyncio.open_unix_connection(os.environ["OCTRYX_KNOWLEDGE_PARSER_SOCKET"]), 3
                )
                writer.close()
                await writer.wait_closed()
            except (OSError, TimeoutError):
                await asyncio.sleep(2)
                continue
            outcome = None
            # Checked for every job: a migration can also start while an older worker is still running.
            async with hold_ready_schema(async_engine) as ready:
                if ready:
                    async with async_session_factory() as db:
                        outcome = await projector.project_once(db, worker_id=worker)
            if outcome is None:
                await _pause(stopping)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main(sys.argv[1:]))
