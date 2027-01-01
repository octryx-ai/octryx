"""Validate public package origins and integrity metadata before installing dependencies."""

import base64
import json
import re
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def require(condition: bool, label: str) -> None:
    if not condition:
        raise ValueError(f"Unexpected package source or integrity metadata for {label}")


def artifact(url: str, host: str, label: str) -> None:
    parts = urlsplit(url)
    require(parts.scheme == "https" and parts.netloc == host and not parts.query and not parts.fragment, label)


def check_npm(lock: dict) -> None:
    require(lock["lockfileVersion"] == 3 and len(lock["packages"]) > 1, "npm lock")
    for name, entry in lock["packages"].items():
        if not name:
            continue
        artifact(entry["resolved"], "registry.npmjs.org", name)
        algorithm, _, digest = entry["integrity"].partition("-")
        require(algorithm == "sha512" and len(base64.b64decode(digest, validate=True)) == 64, name)


def check_python(lock: dict, project: dict) -> None:
    local = {project["project"]["name"]: "."}
    for name, entry in project["tool"]["uv"]["sources"].items():
        path = entry["path"]
        require(bool(re.fullmatch(r"[a-z0-9-]+-sdk", path)) and entry.get("editable") is True, name)
        local[name] = path
    require(bool(lock["package"]), "Python lock")
    for package in lock["package"]:
        name = package["name"]
        if name in local:
            require(package["source"] == {"editable": local[name]}, name)
            continue
        require(package["source"] == {"registry": "https://pypi.org/simple"}, name)
        files = list(package.get("wheels", []))
        if "sdist" in package:
            files.append(package["sdist"])
        require(bool(files), name)
        for entry in files:
            artifact(entry["url"], "files.pythonhosted.org", name)
            require(bool(re.fullmatch(r"sha256:[0-9a-f]{64}", entry["hash"])), name)


def main() -> None:
    for path in ("frontend/chat", "docker/runner/browser-mcp"):
        check_npm(json.loads((ROOT / path / "package-lock.json").read_text(encoding="utf-8")))
    backend = ROOT / "backend"
    check_python(tomllib.loads((backend / "uv.lock").read_text()), tomllib.loads((backend / "pyproject.toml").read_text()))


if __name__ == "__main__":
    main()
