"""Render an evidence link with optional section and source lines."""

def markdown_citation(
    title: str, url: str | None, section_path: tuple[str, ...], lines: tuple[int, int] | None = None
) -> str:
    label = f"{title} § {section_path[-1]}" if section_path else title
    if lines is not None:
        label = f"{label} L{lines[0]}" if lines[0] == lines[1] else f"{label} L{lines[0]}-{lines[1]}"
    label = label.replace("[", "(").replace("]", ")")
    return f"[{label}]({url})" if url else f"{label} (no link)"
