"""Run texts about the pull request size limit (``workflow_runs/pr_size``), in the run area of the catalog."""

from __future__ import annotations

from ..contract import PromptKeySpec
from .run import AREA, _group

_LINES = ("lines", "The pull request size limit in changed lines (the workflow's or the Workspace's).")


def _spec(key: str, title: str, seed: str, *placeholders: tuple[str, str]) -> PromptKeySpec:
    label, order = _group(key)
    return PromptKeySpec(key=f"run.{key}", area=AREA, title=title, seed=seed,
                         placeholders=frozenset(name for name, _text in placeholders), group=label, group_order=order,
                         placeholder_descriptions=placeholders)


SPECS: tuple[PromptKeySpec, ...] = (
    _spec("brief.pr_size_limit", "Phase brief: the pull request size limit when planning",
          "- A pull request of this workflow holds at most {lines} changed lines (lockfiles and binary files not "
          "counted). Plan so each story stays below it: split larger work into smaller stories now; a change over "
          "the limit does not get its pull request and the run waits for a person.", _LINES),
    _spec("pause.pr_too_large", "Pause: The change is too large for one pull request",
          "The change is over the pull request size limit of this workflow or Workspace. Next: split the work into "
          "smaller stories (change the plan), or a Workspace admin opens it as one pull request with a reason."),
)

__all__ = ["SPECS"]
