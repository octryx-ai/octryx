"""A changed plan reports for itself, even in the same words; issues, stories and tool changes exist once."""

from __future__ import annotations

from ....models import WorkflowRun
from .external_writes import COMMENT_PREFIX, ROUND_PREFIX, SCM_COMMENT_PREFIX, forget_delivered


def forget_comments(run: WorkflowRun) -> None:
    # Only the delivered ones: an unclear send keeps its slot and is still looked up.
    forget_delivered(run, slots=(COMMENT_PREFIX, ROUND_PREFIX, SCM_COMMENT_PREFIX))


__all__ = ["forget_comments"]
