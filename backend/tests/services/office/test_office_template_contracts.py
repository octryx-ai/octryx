"""The AI template builder works through the public contracts of the template packages it depends on."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from app import services
from app.services.office_ai_template.assets import build_asset_catalog
from app.services.office_ai_template.presentation import LayoutCatalog, write_empty_decks
from app.services.office_template_package.assets import refresh_asset_entry
from tests.guards._import_graph import index_sources
from tests.guards._private_imports import private_references

SERVICES = Path(services.__file__).parent
PRESENTATION_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
RELATIONSHIPS_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.presentationml"
SVG = "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><title>company logo</title></svg>"


def _write_deck(path: Path) -> Path:
    layout = (
        f'<p:sldLayout xmlns:p="{PRESENTATION_NS}"><p:cSld name="{{name}}"><p:spTree><p:sp><p:nvSpPr><p:nvPr>'
        '<p:ph type="title" idx="0"/></p:nvPr></p:nvSpPr></p:sp></p:spTree></p:cSld></p:sldLayout>'
    )
    with zipfile.ZipFile(path, "w") as deck:
        deck.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            f'<Override PartName="/ppt/presentation.xml" ContentType="{CONTENT_TYPE}.template.main+xml"/>'
            f'<Override PartName="/ppt/slides/slide1.xml" ContentType="{CONTENT_TYPE}.slide+xml"/></Types>',
        )
        deck.writestr("ppt/presentation.xml", f'<p:presentation xmlns:p="{PRESENTATION_NS}"/>')
        deck.writestr("ppt/_rels/presentation.xml.rels", f'<Relationships xmlns="{RELATIONSHIPS_NS}"/>')
        deck.writestr("ppt/slideLayouts/slideLayout10.xml", layout.format(name="Closing"))
        deck.writestr("ppt/slideLayouts/slideLayout2.xml", layout.format(name="Cover"))
        deck.writestr("ppt/slides/slide1.xml", f'<p:sld xmlns:p="{PRESENTATION_NS}"/>')
        deck.writestr(
            "ppt/slides/_rels/slide1.xml.rels",
            f'<Relationships xmlns="{RELATIONSHIPS_NS}"><Relationship Id="rId1" Target="../media/logo.svg"/>'
            "</Relationships>",
        )
    return path


def _packaged_logo(package_root: Path) -> Path:
    logo = package_root / "assets" / "media" / "logo.svg"
    logo.parent.mkdir(parents=True)
    logo.write_text(SVG, encoding="utf-8")
    return logo


@pytest.mark.parametrize("module", ["office.ai_template", "office_ai_template.assets"])
def test_ai_template_modules_use_no_private_names_of_other_packages(module):
    index = index_sources({
        path.relative_to(SERVICES.parents[1]).as_posix(): path.read_text(encoding="utf-8")
        for package in ("office", "office_ai_template", "office_template_package")
        for path in (SERVICES / package).glob("*.py")
    })
    assert private_references(index, f"app.services.{module}") == set()


def test_layout_catalog_lists_layouts_in_order_and_refuses_unknown_names(tmp_path):
    catalog = LayoutCatalog.read(_write_deck(tmp_path / "deck.potx"))

    assert [entry["layout_name"] for entry in catalog.entries] == ["Cover", "Closing"]
    assert catalog.require("Closing")["placeholders"] == [{"type": "title", "index": "0"}]
    with pytest.raises(ValueError, match="layout not found in template: Missing"):
        catalog.require("Missing")


def test_empty_decks_share_the_layouts_and_differ_in_document_type(tmp_path):
    source = _write_deck(tmp_path / "deck.potx")
    working, template = tmp_path / "ai.pptx", tmp_path / "ai.potx"

    write_empty_decks(source, working_pptx=working, ai_potx=template)

    for path, kind in ((working, "presentation"), (template, "template")):
        with zipfile.ZipFile(path) as deck:
            content_types = deck.read("[Content_Types].xml").decode("utf-8")
            assert not [name for name in deck.namelist() if name.startswith("ppt/slides/")]
        assert f"{CONTENT_TYPE}.{kind}.main+xml" in content_types
        assert "/ppt/slides/" not in content_types
        assert LayoutCatalog.read(path) == LayoutCatalog.read(source)


def test_refreshed_asset_entry_follows_a_moved_package_and_keeps_the_input(tmp_path):
    logo = _packaged_logo(tmp_path)
    stored = {"path": "/moved/away/logo.svg", "category": "vector", "tags": ["stale"], "size_bytes": 7}

    entry = refresh_asset_entry(stored, tmp_path)

    assert entry["path"] == str(logo)
    assert (entry["width"], entry["height"], entry["size_bytes"]) == (100, 100, 7)
    assert {"logo", "brand", "vector"} <= set(entry["tags"])
    assert "stale" not in entry["tags"]
    assert stored["path"] == "/moved/away/logo.svg"


def test_refreshed_asset_entry_keeps_stored_metadata_when_the_file_is_gone(tmp_path):
    stored = {"path": "/moved/away/gone.svg", "category": "vector", "tags": ["logo"]}

    assert refresh_asset_entry(stored, tmp_path) == stored


def test_asset_catalog_adds_the_role_whose_source_slide_shows_the_asset(tmp_path):
    source = _write_deck(tmp_path / "deck.potx")
    logo = _packaged_logo(tmp_path / "package")
    manifest = {
        "theme_colors": {"accent1": "2A3F6B"},
        "assets": [
            {"path": str(logo), "category": "vector"},
            {"path": "/gone/photo.png", "category": "raster"},
        ],
    }
    roles = [{"role": "brand_slide", "source_slide_number": 1}, {"role": "unused"}]

    catalog = build_asset_catalog(manifest, extracted_root=tmp_path / "package", roles=roles, source=source)

    assert catalog["theme_colors"] == {"accent1": "2A3F6B"}
    [vector] = catalog["vector_assets"]
    assert "brand_slide" in vector["preferred_roles"]
    assert "unused" not in vector["preferred_roles"]
    assert catalog["raster_assets"] == [{"path": "/gone/photo.png", "category": "raster"}]
