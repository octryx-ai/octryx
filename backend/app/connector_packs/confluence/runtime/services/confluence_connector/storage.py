"""Shared normalization of Confluence storage-format payloads."""


def normalize_storage_content(content: str) -> str:
    text = str(content or "").strip()
    if text and "<" not in text:
        escaped = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return f"<p>{escaped}</p>"
    return text
