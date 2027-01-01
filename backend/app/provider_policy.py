"""Read installed contributions in manifest order, rejecting conflicting keys."""

from app.connector_registry import provider_modules


def policies():
    return provider_modules("policy", point="tools.policy")


def selected(attribute: str) -> tuple[str, ...]:
    return tuple(key for key, policy in policies().items() if getattr(policy, attribute, False))


def entries(attribute: str) -> tuple:
    return tuple(value for policy in policies().values() for value in getattr(policy, attribute, ()))


def mapping(attribute: str) -> dict:
    result = {}
    for policy in policies().values():
        for name, value in getattr(policy, attribute, {}).items():
            if name in result:
                raise ValueError(f"Duplicate {attribute} for {name}")
            result[name] = value
    return result
