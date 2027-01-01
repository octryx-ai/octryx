"""Turn evidence shared by the deterministic presentation and document composers."""

from ._presentation_diagrams import evidence_diagram_images
from ._presentation_evidence import (
    AWS_SNAPSHOT_TOOL,
    MAX_DIAGRAM_IMAGES,
    aws_snapshot_from_history,
    diagram_images_from_history,
    externalized_snapshot_artifact_id,
    knowledge_facts_from_history,
    load_snapshot_artifact,
    snapshot_is_usable,
)

__all__ = [
    "AWS_SNAPSHOT_TOOL",
    "MAX_DIAGRAM_IMAGES",
    "aws_snapshot_from_history",
    "diagram_images_from_history",
    "evidence_diagram_images",
    "externalized_snapshot_artifact_id",
    "knowledge_facts_from_history",
    "load_snapshot_artifact",
    "snapshot_is_usable",
]
