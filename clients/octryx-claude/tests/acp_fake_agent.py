from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from octryx_claude.acp_server import AcpAgent, serve
from octryx_claude.acp_store import AcpStore
from octryx_claude.state import LocalState
from tests.acp_support import Opener

STATE_ENV = "OCTRYX_ACP_FAKE_STATE"  # a state folder: the fake keeps its sessions there, so a later process loads them


async def _main() -> None:
    root = os.environ.get(STATE_ENV)
    served = AcpAgent(Opener(announce_close=True), store=AcpStore(LocalState(Path(root))) if root else None)
    await serve(served, sys.stdin.buffer, sys.stdout.buffer)


if __name__ == "__main__":
    asyncio.run(_main())
