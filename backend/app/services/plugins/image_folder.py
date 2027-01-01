"""The image's plugin folder read package by package. A refused package is not a missing one: the plugin it belongs to
is named here, so the installed version stays on."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING

import yaml
from octryx_plugins.manifest import ID_PATTERN, MANIFEST_FILE
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models.runtime.plugin_install import PluginInstall
from .package import PackageError, PluginPackage, files_from_folder, files_from_zip, read_package

if TYPE_CHECKING:
    from .image import SyncReport


def _claimed_id(files: Mapping[str, bytes]) -> str | None:
    try:
        manifest = yaml.safe_load(files.get(MANIFEST_FILE, b"").decode("utf-8"))
    except (ValueError, yaml.YAMLError, RecursionError):
        return None
    key = manifest.get("id") if isinstance(manifest, dict) else None
    return key if isinstance(key, str) and ID_PATTERN.fullmatch(key) else None


def read_folder(folder: Path, report: SyncReport) -> dict[str, tuple[str, PluginPackage]]:
    found: dict[str, tuple[str, PluginPackage]] = {}
    duplicates: set[str] = set()
    for path in sorted(folder.iterdir()) if folder.is_dir() else []:
        if path.name.startswith("."):
            continue
        files: dict[str, bytes] = {}
        try:
            if path.is_dir():
                files = files_from_folder(path)
            elif path.suffix.lower() == ".zip" and path.is_file():
                files = files_from_zip(path.read_bytes())
            else:
                continue
            package = read_package(files)
        except PackageError as error:
            claimed = _claimed_id(files)
            report.add(path.name, "failed", code="plugin_package_invalid", issues=error.issues,
                       **({"plugin": claimed} if claimed else {}))
            continue
        key = package.manifest.id
        if key in found:
            duplicates.add(key)
            report.add(path.name, "failed", plugin=key, code="plugin_duplicate_in_image",
                       message=f"{key} is in the folder more than once ({found[key][0]}, {path.name}).")
            continue
        found[key] = (path.name, package)
    for key in duplicates:  # which one is meant is unclear: neither is installed
        entry, _ = found.pop(key)
        report.add(entry, "failed", plugin=key, code="plugin_duplicate_in_image",
                   message=f"{key} is in the folder more than once.")
    return found


async def refused_plugins(db: AsyncSession, report: SyncReport) -> set[str]:
    failed = [item for item in report.entries if item["outcome"] == "failed"]
    unnamed = {item["entry"] for item in failed if not item.get("plugin")}
    refused = {item["plugin"] for item in failed if item.get("plugin")}
    if unnamed:
        rows = (await db.execute(select(PluginInstall.plugin_key, PluginInstall.source_json))).all()
        refused |= {key for key, source in rows if (source or {}).get("entry") in unnamed}
    return refused


__all__ = ["read_folder", "refused_plugins"]
