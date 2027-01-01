"""Offline staging of trusted pure Python provider wheels in dedicated operator directories."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from importlib.metadata import distributions
from pathlib import Path
from zipfile import ZipFile

_MARKER = ".octryx-provider.json"
_LIMIT = 64 * 1024 * 1024


def _wheel(source: Path, destination: Path, digest: str) -> None:
    if not re.fullmatch(r"[\w.]+-[\w.]+-py3-none-any\.whl", source.name) or not source.is_file():
        raise ValueError("Expected a local py3-none-any wheel")
    if source.stat().st_size > _LIMIT or not re.fullmatch(r"[a-fA-F0-9]{64}", digest):
        raise ValueError("Check wheel size and SHA-256")
    shutil.copyfile(source, destination)
    if hashlib.sha256(destination.read_bytes()).hexdigest() != digest.lower():
        raise ValueError("Wheel SHA-256 mismatch")
    with ZipFile(destination) as archive:
        if sum(entry.file_size for entry in archive.infolist()) > _LIMIT:
            raise ValueError("Wheel exceeds the uncompressed limit")
        for entry in archive.infolist():
            parts = entry.filename.split("/")
            if (len(parts) < 2 or "\\" in entry.filename or any(p in ("", ".", "..") for p in parts)
                    or parts[0].endswith(".data") or entry.filename.endswith((".pth", ".pyc"))):
                raise ValueError("Unsafe or unsupported wheel member")


def _entry(root: Path):
    packages = list(distributions(path=[str(root)]))
    if len(packages) != 1:
        raise ValueError("Expected one wheel")
    entries = list(packages[0].entry_points)
    if len(entries) != 1 or entries[0].group != "octryx.providers":
        raise ValueError("Expected one native provider entry point and no other scripts")
    entry = entries[0]
    if not entry.name.isidentifier() or entry.value != f"octryx_provider_{entry.name}:PROVIDER":
        raise ValueError("Expected octryx_provider_<key>:PROVIDER")
    if not (root / entry.module / "__init__.py").is_file():
        raise ValueError("Missing provider package")
    for child in root.iterdir():
        if child.name != entry.module and not child.name.endswith(".dist-info"):
            raise ValueError("Unexpected top-level wheel content")
    return entry


def _inventory(root: Path) -> dict[str, str]:
    result = {}
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("Refusing a linked provider file")
        if path.is_dir():
            result[path.relative_to(root).as_posix()] = "directory"
        elif path.is_file() and path != root / _MARKER:
            result[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
        elif path != root / _MARKER:
            raise ValueError("Unexpected provider directory entry")
    return result


def _run(args, **kwargs):
    result = subprocess.run([sys.executable, *args], capture_output=True, **kwargs)
    if result.returncode:
        raise ValueError("Provider staging failed: check pip, host dependencies and extension contracts")


def install(wheel: Path, target: Path, digest: str) -> str:
    if target.is_symlink() or target.exists() or not target.parent.is_dir():
        raise ValueError("Use a new dedicated directory under an existing operator-owned parent")
    with tempfile.TemporaryDirectory(dir=target.parent) as scratch:
        staged = Path(scratch) / "package"
        copy = Path(scratch) / wheel.name
        _wheel(wheel, copy, digest)
        _run(["-m", "pip", "--isolated", "--disable-pip-version-check", "install", "--no-index", "--no-deps",
              "--no-cache-dir", "--no-compile", "--target", str(staged), str(copy.resolve())])
        key = _entry(staged).name
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(staged.resolve()), env.get("PYTHONPATH"))))
        _run(["-B", "-m", "octryx_connectors.cli", "provider", "check", key], env=env)
        marker = {"key": key, "sha256": digest, "files": _inventory(staged)}
        (staged / _MARKER).write_text(json.dumps(marker), encoding="utf-8")
        staged.rename(target)
    return key


def remove(key: str, target: Path) -> None:
    marker = target / _MARKER
    if target.is_symlink() or marker.is_symlink() or not marker.is_file():
        raise ValueError("Not a managed provider directory")
    data = json.loads(marker.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or data.get("key") != key or not data.get("files")
            or data.get("files") != _inventory(target)):
        raise ValueError("Provider key or directory contents differ; refusing removal")
    with tempfile.TemporaryDirectory(dir=target.parent) as scratch:
        target.rename(Path(scratch) / "removed")
