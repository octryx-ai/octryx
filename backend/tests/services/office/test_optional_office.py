"""Both package sets must start without pretending that uploads require authoring."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[3]

PROBE = """
import importlib.abc
import importlib.util
import sys

enabled = sys.argv[1] == "installed"
if not enabled:
    real_spec = importlib.util.find_spec
    importlib.util.find_spec = lambda name, *a: None if name == "octryx_office" else real_spec(name, *a)

    class Absent(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, *args):
            if fullname.split(".")[0] in {"docx", "pptx", "openpyxl", "octryx_office"}:
                raise AssertionError("unexpected core import: " + fullname)
            if fullname in {"app.tools.office_impl", "app.services.office", "app.tool_definitions.office"}:
                raise AssertionError("unexpected adapter: " + fullname)

    sys.meta_path.insert(0, Absent())

from app.tool_contracts.optional_sdks import OFFICE_AVAILABLE
from app.services.admin.provider._admin_runtime_payload import RUNTIME_SETTINGS_RESPONSE_KEYS, unknown_runtime_settings
from app.tool_contracts.core_catalog import DOMAINS
from app.tool_contracts.catalog import BUILT_IN_TOOL_NAMES
from app.tool_definitions import get_all_definitions
from app.tools.registry_impl._registry_toolset_workspace import TOOL_CLASSES_WORKSPACE
from app.tools.registry_impl._registry_toolset_aux import TOOL_CLASSES_AUX
from app.services.prompt_catalog.seeds import all_seed_specs
from app.web import _build_router
from fastapi import FastAPI

assert OFFICE_AVAILABLE == enabled
assert ("office_template_library" in RUNTIME_SETTINGS_RESPONSE_KEYS) == enabled
assert bool(unknown_runtime_settings({"office_template_library": []})) != enabled
names = {n for _, domain, rows in DOMAINS if domain in {"office", "document", "presentation"} for _, n in rows}
assert len(names) == 19
classes = {getattr(c, "name", None) for c in [*TOOL_CLASSES_WORKSPACE, *TOOL_CLASSES_AUX]}
for inventory in (BUILT_IN_TOOL_NAMES, set(get_all_definitions()), classes):
    assert inventory & names == (names if enabled else set()), inventory & names
assert any(spec.area == "office" for spec in all_seed_specs()) == enabled
app = FastAPI()
app.include_router(_build_router())
paths = set(app.openapi()["paths"])
assert sum(path.endswith("/panel/runtimes") for path in paths) == 1
assert {"/chat/api/upload", "/chat/api/send", "/chat/api/artifact-preview"} <= paths
for suffix in ("/office-templates/upload", "/artifact-actions", "/corp-identities"):
    assert any(path.endswith(suffix) for path in paths) == enabled, suffix
"""


@pytest.mark.parametrize("mode", ["core", "installed"])
def test_office_inventory(mode: str):
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(BACKEND), str(BACKEND / "office-sdk/src")])}
    subprocess.run([sys.executable, "-c", PROBE, mode], cwd=BACKEND, env=env, check=True, timeout=120)


@pytest.mark.asyncio
async def test_artcraft_rejects_unsupported_formats_and_unknown_providers(monkeypatch):
    from app.services.office import render_sandbox as sandbox

    for provider, code in (("artcraft", sandbox.OFFICE_RENDER_UNSUPPORTED), ("unknown", sandbox.OFFICE_PREVIEW_UNAVAILABLE)):
        monkeypatch.setenv("OCTRYX_OFFICE_RENDERER", provider)
        with pytest.raises(sandbox.RenderError) as error:
            await sandbox.convert(b"", ".xlsx", "png", prefix=[])
        assert error.value.code == code
