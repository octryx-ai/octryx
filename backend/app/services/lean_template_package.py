"""OOXML package helpers of the lean template builder: namespaces, relationships, slide order. Importing it registers
the presentation namespaces with ElementTree."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from pathlib import Path

NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"

# Register all namespaces to prevent ns0: prefixes
_NAMESPACES = {
    "": NS_CT,
    "r": NS_R,
    "p": NS_P,
    "a": NS_A,
    "rel": NS_REL,
}
for _prefix, _uri in _NAMESPACES.items():
    ET.register_namespace(_prefix, _uri)

_EXTRA_NS = {
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "p14": "http://schemas.microsoft.com/office/powerpoint/2010/main",
    "p15": "http://schemas.microsoft.com/office/powerpoint/2012/main",
    "p16cid": "http://schemas.microsoft.com/office/powerpoint/2016/slideChunkId",
    "p16sld": "http://schemas.microsoft.com/office/powerpoint/2016/sldId",
    "p16pr": "http://schemas.microsoft.com/office/powerpoint/2016/pptx/re/renderContext",
    "p16chu": "http://schemas.microsoft.com/office/powerpoint/2016/pptx/chunkdatauri",
    "p16csr": "http://schemas.microsoft.com/office/powerpoint/2016/createdSpecialSlideRanges",
}
for _prefix, _uri in _EXTRA_NS.items():
    ET.register_namespace(_prefix, _uri)


def serialize_part(root: ET.Element, default_ns: str) -> bytes:
    data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    # Fix ns0: prefix issue: replace 'xmlns:ns0="URI"' with 'xmlns="URI"' and 'ns0:' with ''
    prefixed_decl = f'xmlns:ns0="{default_ns}"'.encode()
    default_decl = f'xmlns="{default_ns}"'.encode()
    data = data.replace(prefixed_decl, default_decl)
    data = data.replace(b"ns0:", b"")
    return data


PRESENTATION_CT = "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"
TEMPLATE_CT = "application/vnd.openxmlformats-officedocument.presentationml.template.main+xml"

SLIDE_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide"
IMAGE_REL_TYPES = {
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image",
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/video",
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/audio",
    "http://schemas.microsoft.com/office/2007/relationships/media",
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/oleObject",
}


def _resolve_target(base_dir: str, target: str) -> str:
    if target.startswith("/"):
        return target.lstrip("/")
    parts = base_dir.rstrip("/").split("/")
    for part in target.split("/"):
        if part == "..":
            parts.pop()
        else:
            parts.append(part)
    return "/".join(parts)


class PresentationPackage:
    def __init__(self, archive: zipfile.ZipFile) -> None:
        self._archive = archive
        self.names = frozenset(archive.namelist())

    def _relationships(self, part_path: str) -> list[dict[str, str]]:
        part = Path(part_path)
        rels_path = f"{part.parent}/_rels/{part.name}.rels"
        if rels_path not in self.names:
            return []
        root = ET.fromstring(self._archive.read(rels_path))
        return [
            {
                "Id": el.get("Id", ""),
                "Type": el.get("Type", ""),
                "Target": el.get("Target", ""),
            }
            for el in root.findall(f"{{{NS_REL}}}Relationship")
        ]

    def slide_relationships(self) -> list[dict[str, str]]:
        return [rel for rel in self._relationships("ppt/presentation.xml") if rel["Type"] == SLIDE_REL_TYPE]

    def media_of(self, part_path: str) -> set[str]:
        base_dir = str(Path(part_path).parent)
        resolved = {_resolve_target(base_dir, rel["Target"]) for rel in self._relationships(part_path)}
        # Include any file that ends up in ppt/media/
        return {path for path in resolved if "ppt/media/" in path or path.startswith("media/")}

    def slides_in_order(self) -> list[str]:
        pres = ET.fromstring(self._archive.read("ppt/presentation.xml"))
        rels = {rel["Id"]: rel["Target"] for rel in self.slide_relationships()}
        slide_id_list = pres.find(f"{{{NS_P}}}sldIdLst")
        result = []
        if slide_id_list is not None:
            for sld_id in slide_id_list:
                r_id = sld_id.get(f"{{{NS_R}}}id")
                if r_id and r_id in rels:
                    target = rels[r_id]
                    if not target.startswith("/"):
                        target = "ppt/" + target.lstrip("../")
                    result.append(target)
        return result

    def _shape_count(self, slide_path: str) -> int:
        try:
            root = ET.fromstring(self._archive.read(slide_path))
            return len(root.findall(f".//{{{NS_P}}}sp"))
        except Exception:
            return 999

    def example_slides(self) -> set[str]:
        slides_by_layout: dict[str, list[str]] = defaultdict(list)
        for slide_path in self.slides_in_order():
            for rel in self._relationships(slide_path):
                if match := re.search(r"(slideLayout\d+)", rel["Target"]):
                    slides_by_layout[match.group(1)].append(slide_path)
        return {min(slides, key=self._shape_count) for slides in slides_by_layout.values()}


def without_text(data: bytes) -> bytes:
    try:
        root = ET.fromstring(data)
        for node in root.findall(f".//{{{NS_A}}}t"):
            node.text = ""
        return ET.tostring(root, encoding="utf-8", xml_declaration=True)
    except ET.ParseError:
        return data
