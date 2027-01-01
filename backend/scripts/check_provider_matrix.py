"""Exercise each built wheel alone, with declared dependencies and in a complete install."""

import os
import secrets
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from build_connector_providers import ROOT, dependencies

PROBE = ROOT.parents[1] / "tests/services/secure_work/probe_provider_wheels.py"


def selections():
    keys = sorted(p.name for p in ROOT.iterdir() if (p / "__init__.py").is_file())
    yield "none"
    yield from keys
    for key in keys:
        for alternative in dependencies(key):
            yield f"{key},{alternative}"
    yield "jira,servicenow,confluence"
    yield ",".join(keys)


def check(selection: str) -> None:
    env = dict(os.environ, FORCE_SECURE_AUTH_COOKIES="true", JWT_SECRET=secrets.token_hex(32),
               ENCRYPTION_KEY=secrets.token_hex(16))
    subprocess.run([sys.executable, "-I", str(PROBE), sys.argv[1], selection], check=True, env=env, timeout=180)


if __name__ == "__main__":
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_dir():
        raise SystemExit("Provide the directory of freshly built provider wheels")
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(check, selections()))
