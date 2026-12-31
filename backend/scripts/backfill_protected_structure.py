"""Record protected structure counts for a snapshot published before they existed.

Run it from ``backend/`` with the server's environment (database, storage, OCTRYX_BITBUCKET_DC_GITLEAKS), as the
operating-system user of the server. ``REVISION`` is ``last_indexed_commit`` of the repository. The archive is piped,
so this command leaves no copy of it:

    git -C /trusted/clone archive --format=tar.gz REVISION \\
      | .venv/bin/python scripts/backfill_protected_structure.py --repository-id ID --user-id USER_ID

The user must be able to read the repository's Workspace. Only the commit and the number of files are printed.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


async def _run(repository_id: str, user_id: str, archive: bytes) -> dict[str, object]:
    from app.db import async_session_factory
    from app.services.data_access import as_viewer
    from app.services.protected_backfill import backfill_protected

    binary = os.getenv("OCTRYX_BITBUCKET_DC_GITLEAKS", "")
    with as_viewer(user_id):
        async with async_session_factory() as db:
            return await backfill_protected(db, repository_id=repository_id, archive=archive, binary=binary)


def main() -> None:
    from app.services.knowledge.sources.sync.contract import ConnectorError
    from app.services.knowledge.sources.sync.git_repository import MAX_ARCHIVE_BYTES

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repository-id", required=True)
    parser.add_argument("--user-id", required=True)
    args = parser.parse_args()
    archive = sys.stdin.buffer.read(MAX_ARCHIVE_BYTES + 1)
    if len(archive) > MAX_ARCHIVE_BYTES:
        raise SystemExit("refused: the archive is too large")
    try:
        result = asyncio.run(_run(args.repository_id, args.user_id, archive))
    except (ConnectorError, ValueError) as error:
        raise SystemExit(f"refused: {error}") from None
    print(json.dumps(result))


if __name__ == "__main__":
    sys.path.insert(0, str(BACKEND))
    main()
