"""The document and presentation composers use other tool packages through public interfaces only."""

import re
from pathlib import Path

import pytest

from app.tools import diagram
from app.tools.context import ToolContext
from tests.guards._import_graph import BACKEND, index_sources
from tests.guards._private_imports import private_references


@pytest.fixture(scope="module")
def tools_index():
    return index_sources({
        path.relative_to(BACKEND).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted((BACKEND / "app/tools").rglob("*.py"))
    })


@pytest.mark.parametrize("module", [
    "app.tools.document",
    "app.tools.presentation",
    "app.tools.presentation_impl",
    "app.tools.presentation_impl._presentation_diagrams",
    "app.tools.presentation_impl._presentation_evidence",
    "app.tools.presentation_impl._presentation_template",
])
def test_composers_use_no_private_tool_interface(tools_index, module):
    assert private_references(tools_index, module) == set()


def test_shape_library_without_requested_names_matches_every_shape():
    library = diagram.load_shape_library("aws4", None)
    shapes = re.findall(r"^- `([^`]+)`\s*$", library["content"], re.MULTILINE)

    assert len(shapes) == library["shape_count"] > 0
    assert library == diagram.load_shape_library("aws4", shapes)
    assert library["missing_shape_names"] == []


def test_shape_library_with_an_empty_request_matches_nothing():
    assert diagram.load_shape_library("aws4", [])["matched_shapes"] == []


def test_workspace_files_stay_inside_the_workspace(tmp_path: Path):
    from app.tools.office_impl.workspace_files import artifact_for_path, resolve_path

    context = ToolContext(
        user_id="u1", project_ids=[], roles=[], session_id="s1", project_config={},
        workspace_root=str(tmp_path), db=None,
    )
    resolved = resolve_path(context, "documents/report.docx")
    resolved.parent.mkdir()
    resolved.write_bytes(b"docx")

    artifact = artifact_for_path(context, resolved)
    assert artifact["relative_path"] == "documents/report.docx"
    assert artifact["size_bytes"] == 4
    with pytest.raises(ValueError):
        resolve_path(context, "../outside.docx")
