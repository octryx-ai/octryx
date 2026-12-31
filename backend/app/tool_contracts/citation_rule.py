"""The citation rule: the last sentence of the Knowledge tool descriptions and the seed of its prompt catalog key."""

from __future__ import annotations

CITATION_RULE = (
    "State only what a returned passage or fact says: add no comparison with earlier versions, no background "
    "knowledge and no number that no cited source states."
)

__all__ = ["CITATION_RULE"]
