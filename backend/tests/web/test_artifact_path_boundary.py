"""Web routes take artifact paths from the path service and templates from the public web context."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.services import workspace_root_service as roots
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import python_edges

SERVICE = "app.services.workspace_root_service"
PRIVATE_OWNERS = ("app.web._context", "app.web.chat._tool_artifacts")


@pytest.fixture
def app_root(monkeypatch, tmp_path) -> Path:
    root = (tmp_path / "app-root").resolve()
    monkeypatch.setattr(roots, "APP_WORKSPACE_ROOT", root)
    return root


def test_no_module_reaches_into_a_private_path_or_context_owner():
    sources = {
        path: text for path, text in app_sources().items()
        if path.startswith("app/web/") or path == "app/services/workspace_root_service.py"
    }
    graph, private = python_edges(index_sources(sources))
    assert [edge for edge in sorted(private) if any(f"-> {owner}" in edge for owner in PRIVATE_OWNERS)] == []
    assert not graph.get(SERVICE)
    assert SERVICE in graph["app.web.route_security"]


async def test_a_draft_upload_is_stored_and_served_below_the_one_root(client, auth_headers, app_root):
    response = await client.post(
        "/admin/chat/api/upload", headers=auth_headers, files={"files": ("../notes 1.txt", b"hello", "text/plain")})
    assert response.status_code == 200, response.text
    stored = response.json()["files"][0]
    assert stored["name"] == "notes-1.txt"
    assert Path(stored["path"]).is_relative_to(app_root / "uploads" / "chat")
    assert app_root / stored["relativePath"] == Path(stored["path"])
    for path in (stored["path"], stored["relativePath"]):
        served = await client.get("/admin/chat/api/artifact", params={"path": path}, headers=auth_headers)
        assert (served.status_code, served.text) == (200, "hello")


async def test_a_symlink_out_of_the_upload_root_is_refused_even_for_an_admin(client, auth_headers, app_root, tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    link = app_root / "uploads" / "chat" / "draft-abc" / "notes.txt"
    link.parent.mkdir(parents=True)
    link.symlink_to(outside)
    response = await client.get("/admin/chat/api/artifact", params={"path": str(link)}, headers=auth_headers)
    assert response.status_code == 403
    assert "secret" not in response.text
