"""Install one operator policy from stdin, optionally sampling a catalog with a separate read-only DSN."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

from app.services.code_intelligence.delivery_postgres import check_index


async def sample_index(policy: dict, params: dict) -> None:
    import asyncpg

    check, = [c for c in policy["checks"] if c["kind"] == "index" and c["id"] == params["id"]]
    if check["change_commit"] != policy["change_commit"]:
        raise ValueError("Unrelated check")
    db = await asyncpg.connect(
        dsn=os.environ["OCTRYX_PROBE_DSN"], timeout=5, command_timeout=8,
        server_settings={"default_transaction_read_only": "on"},
    )
    try:
        if await db.fetchval("SELECT current_database()") != params["database"]:
            raise ValueError("Unexpected database")
        result = await check_index(db, **params["expected"])
    finally:
        await db.close(timeout=5)
    policy["samples"] = [
        row for row in policy.get("samples", []) if row["id"] != check["id"]
    ] + [dict(result, id=check["id"], binding=policy["binding"], change_commit=check["change_commit"])]


def install(workspace: str, policy: dict) -> str:
    from app.services.code_intelligence.delivery_live import watch_directory  # noqa: PLC0415
    from app.services.code_intelligence.delivery_trace import _path, _read  # noqa: PLC0415

    scope = policy["scope"]
    fields = {"workspace_id", "source_repository", "deployment_repository", "environment", "component"}
    if set(scope) != fields or scope["workspace_id"] != workspace:
        raise ValueError("Invalid scope")
    row, = [row for row in _read(workspace) if all(getattr(row, k) == v for k, v in scope.items())]
    if not any(link.source_commit == policy["change_commit"] for link in row.links):
        raise ValueError("Change is not referenced by the published manifest")
    raw = json.dumps(policy, allow_nan=False).encode()
    if len(raw) > 65536:
        raise ValueError("Policy too large")
    folder = watch_directory(_path(workspace).parent, scope)
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as out:
        try:
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
            os.replace(out.name, folder / "policy.json")
        finally:
            Path(out.name).unlink(missing_ok=True)
    return folder.name


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace_id")
    parser.add_argument("--index-check", type=Path, help="Operator JSON with id, database and expected catalog fields")
    args = parser.parse_args()
    try:
        policy = json.load(sys.stdin)
        if args.index_check:
            asyncio.run(sample_index(policy, json.loads(args.index_check.read_text())))
        print(install(args.workspace_id, policy))
    except Exception:
        sys.exit("Policy installation failed. Check the target, policy and probe configuration.")


if __name__ == "__main__":
    main()
