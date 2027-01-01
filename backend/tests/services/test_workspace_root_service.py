"""One service owns the application's workspace root and every upload location below it."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.services import workspace_root_service as roots
from app.services.office.documents import TemplatePathNotAllowedError, resolve_explicit_template_path

REPOSITORY = Path(__file__).resolve().parents[3]


@pytest.fixture
def app_root(monkeypatch, tmp_path) -> Path:
    root = (tmp_path / "app-root").resolve()
    root.mkdir()
    monkeypatch.setattr(roots, "APP_WORKSPACE_ROOT", root)
    return root


def test_the_default_root_is_the_repository():
    assert roots.resolve_app_workspace_root() == REPOSITORY


def test_every_location_follows_the_one_root(app_root):
    assert roots.resolve_app_workspace_root() == app_root
    assert roots.chat_upload_root() == app_root / "uploads" / "chat"
    assert roots.office_template_upload_root() == app_root / "uploads" / "office-templates"
    assert roots.office_template_import_root() == app_root / "uploads" / "office-templates" / "imports"
    assert roots.office_sample_root() == app_root / "data" / "office-samples"


def test_a_symlink_or_a_sibling_prefix_is_not_within_the_root(app_root, tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    (app_root / "link.txt").symlink_to(outside)
    assert roots.path_within_root(app_root / "file.txt", app_root)
    assert roots.path_within_root(app_root, app_root)
    assert not roots.path_within_root(app_root / "link.txt", app_root)
    assert not roots.path_within_root(app_root / ".." / "outside.txt", app_root)
    assert not roots.path_within_root(tmp_path / "app-root-other" / "file.txt", app_root)


def test_an_uploaded_office_template_is_an_allowed_explicit_template(app_root, tmp_path):
    workspace = tmp_path / "session"
    uploaded = roots.office_template_upload_root() / "deck.potx"
    assert resolve_explicit_template_path(workspace, str(uploaded)) == uploaded
    with pytest.raises(TemplatePathNotAllowedError):
        resolve_explicit_template_path(workspace, str(app_root / "uploads" / "chat" / "deck.potx"))


def test_a_template_symlink_out_of_the_upload_root_is_refused(app_root, tmp_path):
    outside = tmp_path / "outside.potx"
    outside.write_text("secret", encoding="utf-8")
    link = roots.office_template_upload_root() / "deck.potx"
    link.parent.mkdir(parents=True)
    link.symlink_to(outside)
    with pytest.raises(TemplatePathNotAllowedError):
        resolve_explicit_template_path(tmp_path / "session", str(link))
