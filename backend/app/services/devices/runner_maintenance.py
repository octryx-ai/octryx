"""Local operator command for abandoned server registrations. Preview unless explicitly applied."""

from __future__ import annotations

import argparse
import asyncio

from ...db import async_session_factory
from ..data_access import platform_maintenance
from .runner_pool import pause_stale_runners

HISTORY_REASON = "runner maintenance: exclude registrations with job history in any workspace"


async def run(apply: bool) -> int:
    async with platform_maintenance(HISTORY_REASON), async_session_factory() as db:
        count = await pause_stale_runners(db, dry_run=not apply)
        if apply:
            await db.commit()
        else:
            await db.rollback()
        return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Pause eligible server registrations.")
    args = parser.parse_args()
    count = asyncio.run(run(args.apply))
    print(f"{'Paused' if args.apply else 'Eligible'} server registrations: {count}")


if __name__ == "__main__":
    main()
