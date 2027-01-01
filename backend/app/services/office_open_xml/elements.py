"""Reading text and placeholders from presentation elements, and the slugs made of what they say."""

from __future__ import annotations

import re
from xml.etree import ElementTree as ET

from .namespaces import NS_A, NS_P


def slugify(value: str, *, fallback: str = "profile") -> str:
    normalized = re.sub(r"[^a-z0-9]+", "-", str(value or "").strip().lower()).strip("-")
    return normalized or fallback


def icon_slugify(value: str) -> str:
    cleaned = re.sub(r"^ICO_", "", str(value or "").strip(), flags=re.IGNORECASE)
    cleaned = re.sub(r"[^\w\-]", "_", cleaned)
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    return cleaned.lower() or "icon"


def ppt_text(element: ET.Element) -> str:
    parts: list[str] = []
    for node in element.findall(f".//{{{NS_A}}}t"):
        if node.text:
            parts.append(node.text)
    return " ".join(parts).strip()


def placeholder_meta(shape: ET.Element) -> tuple[str, int] | None:
    placeholder = shape.find(f".//{{{NS_P}}}ph")
    if placeholder is None:
        return None
    placeholder_type = str(placeholder.attrib.get("type") or "body").strip() or "body"
    try:
        placeholder_index = int(placeholder.attrib.get("idx", 0))
    except (TypeError, ValueError):
        placeholder_index = 0
    return placeholder_type, placeholder_index


__all__ = ["icon_slugify", "placeholder_meta", "ppt_text", "slugify"]
