"""Live views of registered levels for workspace and model policy."""

from collections.abc import Iterator, Sequence, Set
from typing import Any

from .levels import level_registry


class _LevelOrder(Sequence[str]):
    def __getitem__(self, index: Any) -> Any:
        return level_registry().order[index]

    def __len__(self) -> int:
        return len(level_registry().order)

    def __iter__(self) -> Iterator[str]:
        return iter(level_registry().order)

    def __contains__(self, value: object) -> bool:
        return value in level_registry()

    def __eq__(self, other: object) -> bool:
        return tuple(self) == (tuple(other) if isinstance(other, Sequence) and not isinstance(other, str) else other)

    def __hash__(self) -> int:
        return hash(tuple(self))

    def __repr__(self) -> str:
        return repr(tuple(self))


class _LevelSet(Set[str]):
    def __init__(self, *, model_levels: bool = False) -> None:
        self._model_levels = model_levels

    def _keys(self) -> tuple[str, ...]:
        registry = level_registry()
        return registry.model_levels() if self._model_levels else registry.order

    def __contains__(self, value: object) -> bool:
        return value in self._keys()

    def __iter__(self) -> Iterator[str]:
        return iter(self._keys())

    def __len__(self) -> int:
        return len(self._keys())

    def __repr__(self) -> str:
        return repr(frozenset(self._keys()))


# Ascending sensitivity, from the one level registry, so the gateway and the platform classification service can
# never drift into two different orders.
DATA_CLASSIFICATION_ORDER: Sequence[str] = _LevelOrder()
DATA_CLASSIFICATION_LEVELS: Set[str] = _LevelSet()
# The levels a model may be cleared for (a gateway alias's ``data_policy_class``): every level whose
# ``models_allowed`` is on (the built-in top level, Secret, is not).
MODEL_DATA_POLICY_CLASSES: Set[str] = _LevelSet(model_levels=True)
