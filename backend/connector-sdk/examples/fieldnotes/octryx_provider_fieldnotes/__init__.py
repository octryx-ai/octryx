"""Read an operator-published notebook. Discovery performs no I/O."""

from octryx_connectors import Extension, Provider

PROVIDER = Provider(
    key="fieldnotes",
    label="Field notes",
    extensions=(
        Extension("work.events", "events"),
        Extension("workflow.rules", "rules"),
        Extension("knowledge.source", "documents"),
        Extension("review.specification", "specifications"),
        Extension("code_intelligence.evidence", "evidence"),
    ),
)
