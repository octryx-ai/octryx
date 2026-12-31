"""Staged identity resolution: weak signals become ``needs_review`` proposals, every applied link can be undone."""

from __future__ import annotations

from .links import ORIGIN_AUTOMATIC, ORIGIN_REVIEWED, IdentityLinkError, are_separated, attribute_source, current_node
from .merge import decide_merge_proposal, merge_nodes, propose_identity_review
from .proposals import _EMBEDDING_SIGNAL, _EMBEDDING_THRESHOLD, _NAME_SIGNAL, _name_key, propose_identity_merges
from .undo import undo_identity_link

__all__ = [
    "ORIGIN_AUTOMATIC",
    "ORIGIN_REVIEWED",
    "_EMBEDDING_SIGNAL",
    "_EMBEDDING_THRESHOLD",
    "_NAME_SIGNAL",
    "IdentityLinkError",
    "_name_key",
    "are_separated",
    "attribute_source",
    "current_node",
    "decide_merge_proposal",
    "merge_nodes",
    "propose_identity_merges",
    "propose_identity_review",
    "undo_identity_link",
]
