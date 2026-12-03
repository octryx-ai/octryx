"""What Octryx sends to Teams never makes Teams fetch an image address from the text: a Markdown or HTML image
becomes its alt text and its address as code, which is neither loaded, linked nor previewed."""

from __future__ import annotations

import re

_INLINE_IMAGE = re.compile(r"!\[([^\]\n]*)\]\(\s*<?([^)\s>]*)>?(?:\s+[\"'][^\"'\n]*[\"'])?\s*\)")
_REFERENCE_IMAGE = re.compile(r"!\[([^\]\n]*)\]\[[^\]\n]*\]")
_HTML_IMAGE = re.compile(r"<img\b[^>]*?\bsrc\s*=\s*([\"']?)([^\"'\s>]*)\1[^>]*>", re.IGNORECASE)
_HTML_IMAGE_WITHOUT_SOURCE = re.compile(r"<img\b[^>]*>", re.IGNORECASE)


def _code(address: str) -> str:
    address = address.replace("`", "")
    return f"`{address}`" if address else ""


def _shown(alt: str, address: str) -> str:
    return ": ".join(part for part in (alt.strip(), _code(address)) if part)


# Model text over fetched pages or tickets can carry an injected image whose address sends data out when fetched.
def without_images(text: str) -> str:
    text = _HTML_IMAGE.sub(lambda match: _code(match.group(2)), text)
    text = _HTML_IMAGE_WITHOUT_SOURCE.sub("", text)
    text = _INLINE_IMAGE.sub(lambda match: _shown(match.group(1), match.group(2)), text)
    # A reference image's address sits in its definition line, which stays a plain link like any other.
    return _REFERENCE_IMAGE.sub(lambda match: match.group(1), text).replace("![", "[")


__all__ = ["without_images"]
