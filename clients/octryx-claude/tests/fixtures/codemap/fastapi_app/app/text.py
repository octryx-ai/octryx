def normalize_name(name: str) -> str:
    return " ".join(name.split())


def slugify(name: str) -> str:
    return normalize_name(name).lower().replace(" ", "-")
