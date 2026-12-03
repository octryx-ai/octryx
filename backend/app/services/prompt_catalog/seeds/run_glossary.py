"""Run texts that hand a phase the Workspace's own words (``workspace_settings/glossary``), in the run area."""

from __future__ import annotations

from ..contract import PromptKeySpec
from .run import AREA, _group


def _spec(key: str, title: str, seed: str, *placeholders: tuple[str, str]) -> PromptKeySpec:
    label, order = _group(key)
    return PromptKeySpec(key=f"run.{key}", area=AREA, title=title, seed=seed,
                         placeholders=frozenset(name for name, _text in placeholders), group=label, group_order=order,
                         placeholder_descriptions=placeholders)


SPECS: tuple[PromptKeySpec, ...] = (
    _spec("brief.glossary_head", "Phase brief: the Workspace's words this work uses",
          "The team's own words in this work (the Workspace's glossary; use them, not the words to avoid):"),
    _spec("brief.glossary_term", "Phase brief: one term of the Workspace's glossary",
          "- {term}: {meaning}", ("term", "The Workspace's term as it writes it."),
          ("meaning", "Its definition, its synonyms and the words to avoid, as the glossary has them.")),
)

__all__ = ["SPECS"]
