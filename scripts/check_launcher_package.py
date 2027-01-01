"""Compare the installable launcher wheel with the package served by the API."""

from __future__ import annotations

import io
import sys
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.octryx_client.artifact import build_artifact  # noqa: E402


def payload(wheel: ZipFile) -> dict[str, bytes]:
    return {name: wheel.read(name) for name in wheel.namelist() if name.startswith("octryx_claude/")}


def check_launcher_package(path: Path) -> None:
    client = ROOT / "clients" / "octryx-claude"
    served = build_artifact(client, ROOT / "backend" / "scripts")
    with ZipFile(path) as wheel, ZipFile(io.BytesIO(served.content)) as reference:
        actual, expected = payload(wheel), payload(reference)
    different = sorted(name for name in actual.keys() | expected.keys() if actual.get(name) != expected.get(name))
    if different:
        raise SystemExit("Launcher wheel differs from the API package: " + ", ".join(different))
    print(f"Launcher payload matches {served.filename} ({len(expected)} files)")


if __name__ == "__main__":
    check_launcher_package(Path(sys.argv[1]))
