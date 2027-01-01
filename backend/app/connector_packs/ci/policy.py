"""Provider activation and tool policy metadata."""

from app.connector_registry import providers

CONFIG_KEYS = {
    "ci_pipelines": (
        "azure_devops_url",
        "azure_devops_pat",
        "azure_devops_project",
        "gitlab_url",
        "gitlab_token",
        "gitlab_token_secret_ref",
        "gitlab_group",
        "github_url",
        "github_token",
        "github_token_secret_ref",
        "github_owner",
    )
}

MEMBERS = {"ci_pipelines": ("github", "gitlab", "azure_devops")}

OWNERS = {
    "cancel_pipeline": "ci_pipelines",
    "get_artifact": "ci_pipelines",
    "get_job_logs": "ci_pipelines",
    "get_pipeline_logs": "ci_pipelines",
    "get_test_results": "ci_pipelines",
    "list_artifacts": "ci_pipelines",
    "retry_job": "ci_pipelines",
    "trigger_workflow": "ci_pipelines",
}

SHARED_TOOLS = (
    "cancel_pipeline",
    "get_artifact",
    "get_job_logs",
    "get_pipeline_logs",
    "get_test_results",
    "list_artifacts",
    "retry_job",
    "trigger_workflow",
)

WRITES = ("cancel_pipeline", "retry_job", "trigger_workflow")

LABELS = {'ci_pipelines': 'CI pipelines'}

FAMILIES = {'get_pipeline_logs': 'ci_deploy'}


_active = {row[1] for row in providers()["ci"].tools}
OWNERS = {name: owner for name, owner in OWNERS.items() if name in _active}
SHARED_TOOLS = tuple(name for name in SHARED_TOOLS if name in _active)
WRITES = tuple(name for name in WRITES if name in _active)
MEMBERS = {key: tuple(name for name in names if name in providers()) for key, names in MEMBERS.items()}
CONFIG_KEYS = {
    key: tuple(field for field in fields if field.startswith(MEMBERS[key])) for key, fields in CONFIG_KEYS.items()
}
