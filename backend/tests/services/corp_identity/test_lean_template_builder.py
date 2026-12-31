"""The lean AI template keeps one example slide per layout, its media, and no text."""

from __future__ import annotations

import zipfile
from pathlib import Path

from app.services.lean_template_builder import build_lean_ai_template

P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
TEMPLATE = "application/vnd.openxmlformats-officedocument.presentationml.template.main+xml"
PRESENTATION = "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"


def _rels(*rows: tuple[str, str, str]) -> str:
    items = "".join(f'<Relationship Id="{key}" Type="{R}/{kind}" Target="{target}"/>' for key, kind, target in rows)
    return f'<Relationships xmlns="{REL}">{items}</Relationships>'


def _slide(shapes: int) -> str:
    shape = "<p:sp><p:txBody><a:p><a:r><a:t>Customer text</a:t></a:r></a:p></p:txBody></p:sp>"
    return f'<p:sld xmlns:p="{P}" xmlns:a="{A}"><p:cSld><p:spTree>{shape * shapes}</p:spTree></p:cSld></p:sld>'


def _showcase(path: Path) -> Path:
    # Slides 1 and 2 share layout 1 (slide 2 is simpler); slide 3 is the only one on layout 2.
    parts = {
        "[Content_Types].xml": f'<Types xmlns="{CT}"><Override PartName="/ppt/presentation.xml" '
        f'ContentType="{TEMPLATE}"/>' + "".join(
            f'<Override PartName="/ppt/slides/slide{n}.xml" ContentType="slide"/>' for n in (1, 2, 3)) + "</Types>",
        "ppt/presentation.xml": f'<p:presentation xmlns:p="{P}" xmlns:r="{R}"><p:sldIdLst>' + "".join(
            f'<p:sldId id="{255 + n}" r:id="rId{n}"/>' for n in (1, 2, 3)) + "</p:sldIdLst></p:presentation>",
        "ppt/_rels/presentation.xml.rels": _rels(*((f"rId{n}", "slide", f"slides/slide{n}.xml") for n in (1, 2, 3))),
        "ppt/notesSlides/notesSlide2.xml": "<notes/>",
    }
    for number, shapes, layout in ((1, 3, 1), (2, 1, 1), (3, 2, 2)):
        parts[f"ppt/slides/slide{number}.xml"] = _slide(shapes)
        parts[f"ppt/slides/_rels/slide{number}.xml.rels"] = _rels(
            ("rId1", "slideLayout", f"../slideLayouts/slideLayout{layout}.xml"),
            ("rId2", "image", f"../media/slide{number}.png"),
            ("rId3", "notesSlide", f"../notesSlides/notesSlide{number}.xml"))
        parts[f"ppt/media/slide{number}.png"] = f"image {number}"
    for number, name in ((1, "Title"), (2, "Agenda")):
        parts[f"ppt/slideLayouts/slideLayout{number}.xml"] = f'<p:sldLayout xmlns:p="{P}"><p:cSld name="{name}"/></p:sldLayout>'
    parts["ppt/slideLayouts/_rels/slideLayout1.xml.rels"] = _rels(("rId1", "image", "../media/logo.png"))
    parts["ppt/media/logo.png"] = "logo"
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in parts.items():
            archive.writestr(name, content)
    return path


def test_the_simplest_slide_of_each_layout_is_kept_with_its_media_and_without_text(tmp_path):
    source = _showcase(tmp_path / "showcase.potx")
    result = build_lean_ai_template(source, tmp_path / "ai" / "lean.pptx", tmp_path / "ai" / "lean.potx")

    assert result["example_slide_map"] == {"Title": 1, "Agenda": 2}
    assert (result["slide_count"], result["layout_count"], result["media_count"]) == (2, 2, 3)
    with zipfile.ZipFile(result["potx_path"]) as potx, zipfile.ZipFile(result["pptx_path"]) as pptx:
        names = set(potx.namelist())
        assert {name for name in names if name.startswith("ppt/slides/slide")} == {
            "ppt/slides/slide2.xml", "ppt/slides/slide3.xml"}
        assert {name for name in names if name.startswith("ppt/media/")} == {
            "ppt/media/slide2.png", "ppt/media/slide3.png", "ppt/media/logo.png"}
        assert not any("notesSlide" in name for name in names)
        assert b"notesSlide" not in potx.read("ppt/slides/_rels/slide2.xml.rels")
        assert b"Customer text" not in potx.read("ppt/slides/slide2.xml")
        assert b"slide1.xml" not in potx.read("[Content_Types].xml")
        assert b"ns0:" not in potx.read("ppt/_rels/presentation.xml.rels")
        assert TEMPLATE.encode() in potx.read("[Content_Types].xml")
        assert PRESENTATION.encode() in pptx.read("[Content_Types].xml")
