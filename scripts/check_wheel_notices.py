"""Verify redistribution notices in each Octryx wheel before installation."""

from email.parser import BytesParser
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def check(path: Path) -> None:
    with ZipFile(path) as wheel:
        [metadata] = [name for name in wheel.namelist() if name.endswith(".dist-info/METADATA")]
        headers = BytesParser().parsebytes(wheel.read(metadata))
        if headers.get("License-Expression") != "Apache-2.0":
            raise ValueError(f"Missing or unexpected license in {path.name}")
        for name in ("LICENSE", "NOTICE"):
            member = metadata.removesuffix("METADATA") + "licenses/" + name
            if name not in headers.get_all("License-File", []) or wheel.read(member) != (ROOT / name).read_bytes():
                raise ValueError(f"Missing or different {name} in {path.name}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Expected at least one wheel")
    for arg in sys.argv[1:]:
        check(Path(arg))
