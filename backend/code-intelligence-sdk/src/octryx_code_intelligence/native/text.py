def _truncate(value: str, *, max_chars: int = 400) -> str:
    return value if len(value) <= max_chars else value[: max_chars - 1] + "…"
