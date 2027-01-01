"""Optional classification hints contributed by installed tool policies."""

from app.connector_registry import provider_modules


def _policies():
    return provider_modules("policy", point="tools.policy").values()


def markers(category: str) -> tuple[str, ...]:
    return tuple(
        term for policy in _policies()
        for term in getattr(policy, "AGENT_MARKERS", {}).get(category, ())
    )


def priority(name: str, *, admin: bool = False) -> int:
    return sum(
        score for policy in _policies()
        for terms, score in getattr(policy, "ADMIN_PRIORITY" if admin else "AGENT_PRIORITY", ())
        if any(term in name for term in terms)
    )
