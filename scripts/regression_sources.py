"""Copy only checkout inputs, including new source files, without local installs or ignored credentials."""

import os
import shutil
import subprocess
import sys
from pathlib import Path


def export_sources(target: Path) -> None:
    names = subprocess.check_output(["git", "ls-files", "-co", "--exclude-standard", "-z"])
    target.mkdir()
    for raw in names.split(b"\0"):
        if not raw:
            continue
        path = Path(os.fsdecode(raw))
        if path.is_symlink() or not path.is_file():
            continue
        dest = target / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, dest)


if __name__ == "__main__":
    export_sources(Path(sys.argv[1]))
