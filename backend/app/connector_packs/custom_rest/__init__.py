"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("knowledge.source", "knowledge"),
    ),
    key="custom_rest",
    label="Custom REST",
    work=("secure_work_work_intake_sync", "app.services.secure_work.custom_rest.intake_source:SOURCE"),
    knowledge_order=5,
)
