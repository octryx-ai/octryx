"""Locate the Codex executable and check its supported version before a session starts."""

from __future__ import annotations

import os
import re
import shutil
import subprocess

CODEX_PATH_ENV = "OCTRYX_CODEX_PATH"
# 0.169.0: app-server ``hooks/list`` with hook trust, MCP ``http_headers_helper`` and provider ``auth.command``.
MIN_VERSION = (0, 169, 0)
_VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)")


class CodexUnavailableError(Exception):
    def __init__(self, code: str, *, path: str = "", found: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.path = path
        self.found = found

    def hint(self) -> str:
        wanted = ".".join(map(str, MIN_VERSION))
        command = update_command(self.path)
        if self.code == "codex_too_old":
            found = f" (found {self.found})" if self.found else ""
            return (f"needs_configuration: codex_too_old: Codex CLI {wanted} or newer is needed{found}; "
                    f"update with: {command}")
        return (f"needs_configuration: {self.code}: install Codex CLI {wanted} or newer ({command}), or set "
                f"{CODEX_PATH_ENV} to it")


def update_command(path: str) -> str:
    real = os.path.realpath(path) if path else ""
    if "/Cellar/" in real or "/Caskroom/" in real or real.startswith(("/opt/homebrew/", "/home/linuxbrew/")):
        return "brew upgrade codex"
    if "node_modules" in real:
        return "npm install -g @openai/codex@latest"
    return "brew upgrade codex  or  npm install -g @openai/codex@latest"


def parse_version(text: str) -> tuple[int, int, int] | None:
    match = _VERSION.search(text or "")
    return (int(match[1]), int(match[2]), int(match[3])) if match else None


def resolve_codex(environ: dict[str, str] | None = None) -> str:
    env = os.environ if environ is None else environ
    path = env.get(CODEX_PATH_ENV) or shutil.which("codex", path=env.get("PATH")) or ""
    if not path or not os.access(path, os.X_OK):
        raise CodexUnavailableError("codex_not_installed")
    try:
        shown = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=20, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        raise CodexUnavailableError("codex_not_installed") from None
    version = parse_version(shown)
    if version is None or version < MIN_VERSION:
        raise CodexUnavailableError("codex_too_old", path=path,
                                    found=".".join(map(str, version)) if version else "unknown")
    return path
