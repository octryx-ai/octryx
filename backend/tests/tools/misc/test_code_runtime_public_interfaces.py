"""The code, runtime and evidence tools reach each other only through public modules and names."""

from __future__ import annotations

import subprocess
import sys

import pytest

from tests.guards._import_graph import app_sources, index_sources
from tests.guards._private_imports import private_references
from tests.guards._support import REPO_ROOT
from tests.support.new_tools_support import _Ctx

OWNED = ("app.tools.code_impl", "app.tools.runtime_impl", "app.tools.code_structure",
         "app.tools.knowledge_evidence.code_impact")


def test_owned_modules_import_no_private_helper_of_another_package():
    index = index_sources({path: source for path, source in app_sources().items() if path.startswith("app/tools/")})
    owned = [module for module in index.app_modules
             if any(module == name or module.startswith(name + ".") for name in OWNED)]
    assert len(owned) > len(OWNED)
    assert sorted(found for module in owned for found in private_references(index, module)) == []


@pytest.mark.parametrize("module", [
    "app.tools.code_impl", "app.tools.code_structure", "app.tools.runtime_impl.cwd_resolution",
    "app.tools.runtime_impl.execution_events", "app.tools.runtime_impl.workspace_mutation_policy",
    "app.tools.knowledge_evidence.code_impact",
])
def test_each_entry_module_loads_first_in_a_fresh_interpreter(module):
    loaded = subprocess.run([sys.executable, "-c", f"import {module}"], cwd=REPO_ROOT / "backend",
                            capture_output=True, text=True, timeout=60)
    assert loaded.returncode == 0, loaded.stderr


def test_resolve_cwd_keeps_the_workspace_boundary(tmp_path):
    from app.tools.runtime_impl.cwd_resolution import resolve_cwd

    (tmp_path / "src").mkdir()
    assert resolve_cwd(str(tmp_path), "src") == (tmp_path / "src").resolve()
    with pytest.raises(ValueError, match="inside workspace root"):
        resolve_cwd(str(tmp_path), "../elsewhere")


@pytest.mark.asyncio
@pytest.mark.parametrize(("content", "valid"), [("x = 1\n", True), ("def foo(\n", False)])
async def test_write_auto_check_reports_the_syntax_result(tmp_path, monkeypatch, content, valid):
    from app.tools.runtime_impl import _runtime_workspace_files

    async def synced(**_kwargs):
        return {"status": "skipped"}

    monkeypatch.setattr(_runtime_workspace_files, "sync_workspace_file_after_write", synced)
    target = tmp_path / "mod.py"
    target.write_text(content)
    result = await _runtime_workspace_files.WriteWorkspaceFileTool()._after_write(
        {}, {"auto_check": True}, _Ctx(workspace_root=str(tmp_path)), target, None)
    assert result["syntax_check"]["valid"] is valid
