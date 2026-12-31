"""XML namespaces of Office Open XML parts, and the names of the theme colour slots."""

from __future__ import annotations

XML_NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
}
NS_P = XML_NS["p"]
NS_A = XML_NS["a"]
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_SVG = "http://schemas.microsoft.com/office/drawing/2016/SVG/main"

COLOR_NAMES: dict[str, tuple[str, str]] = {
    "dk1": ("Black / dark text", "Primary text on light backgrounds"),
    "lt1": ("White / light text", "Text on dark backgrounds"),
    "dk2": ("Secondary dark", "Secondary text"),
    "lt2": ("Secondary light", "Dividers and subtle backgrounds"),
    "accent1": ("Accent 1", "Primary brand accent"),
    "accent2": ("Accent 2", "Secondary brand accent"),
    "accent3": ("Accent 3", "Additional accent"),
    "accent4": ("Accent 4", "Additional accent"),
    "accent5": ("Accent 5", "Additional accent"),
    "accent6": ("Accent 6", "Additional accent"),
    "hlink": ("Hyperlink", "Hyperlinks"),
    "folHlink": ("Visited hyperlink", "Visited hyperlinks"),
}

__all__ = ["COLOR_NAMES", "NS_A", "NS_P", "NS_R", "NS_SVG", "XML_NS"]
