"""Builds the chat frontend into the served static directory when its build is missing or stale."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

from .runtime_toggles import skip_chat_build_enabled

logger = logging.getLogger(__name__)
STATIC_DIR = (Path(__file__).parent / "web" / "static").resolve()
REPO_ROOT = Path(__file__).resolve().parents[2]
CHAT_FRONTEND_DIR = (REPO_ROOT / "frontend" / "chat").resolve()
CHAT_FRONTEND_BUILD_DIR = (STATIC_DIR / "chat").resolve()


def _chat_frontend_build_missing() -> bool:
    return not (CHAT_FRONTEND_BUILD_DIR / "index.html").exists()


def _chat_frontend_sources_newer_than_build() -> bool:
    build_index = CHAT_FRONTEND_BUILD_DIR / "index.html"
    if not build_index.exists():
        return True
    build_mtime = build_index.stat().st_mtime
    sources = ("src", "public", "package.json", "package-lock.json", "vite.config.ts", "tsconfig.json", "index.html")
    for relative in sources:
        candidate = CHAT_FRONTEND_DIR / relative
        if not candidate.exists():
            continue
        if candidate.is_file():
            if candidate.stat().st_mtime > build_mtime:
                return True
            continue
        for path in candidate.rglob("*"):
            if path.is_file() and path.stat().st_mtime > build_mtime:
                return True
    return False


def ensure_chat_frontend_built() -> None:
    if skip_chat_build_enabled():
        logger.info("Skipping chat frontend build because OCTRYX_SKIP_CHAT_BUILD is enabled")
        return
    if not CHAT_FRONTEND_DIR.exists():
        logger.warning("Chat frontend directory does not exist", extra={"path": str(CHAT_FRONTEND_DIR)})
        return
    if not (_chat_frontend_build_missing() or _chat_frontend_sources_newer_than_build()):
        return
    logger.info("Building chat frontend", extra={"path": str(CHAT_FRONTEND_DIR)})
    try:
        subprocess.run(["npm", "install"], cwd=CHAT_FRONTEND_DIR, check=True)
        subprocess.run(["npm", "run", "build"], cwd=CHAT_FRONTEND_DIR, check=True)
    except FileNotFoundError as exc:
        raise RuntimeError(
            "Chat frontend build requires npm, but npm was not found in PATH. "
            "Install Node.js/npm or set OCTRYX_SKIP_CHAT_BUILD=1 to skip the automatic build."
        ) from exc
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"Chat frontend build failed with exit code {exc.returncode}") from exc
