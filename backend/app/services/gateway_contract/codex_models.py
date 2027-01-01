"""One seat model ranking for device selection and workflow limits."""

# Codex's models on the person's ChatGPT seat, ranked on their own and never mixed with Claude's.
CODEX_TIERS = (("luna", 1), ("terra", 2), ("sol", 3), ("astra", 4))


def is_codex(model: str) -> bool:
    return str(model or "").lower().startswith("gpt-")


def codex_tier(model: str) -> int | None:
    name = str(model or "").lower()
    if not is_codex(name):
        return None
    return next((rank for word, rank in CODEX_TIERS if word in name), None)
