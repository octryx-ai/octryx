"""Tool metadata contributed by installed, trusted provider packages."""

from . import provider_modules


def policy_map(field: str) -> dict:
    values = {}
    for policy in provider_modules("policy", point="tools.policy").values():
        for name, value in getattr(policy, field, {}).items():
            if name in values:
                raise ValueError(f"Duplicate provider entry for {field}: {name}")
            values[name] = value
    return values
