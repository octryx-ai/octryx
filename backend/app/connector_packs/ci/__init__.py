"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
    ),
    requires_any=("github", "gitlab", "azure_devops"),
    key="ci",
    label="CI",
    tool_requires_any=(
        ("get_job_logs", ("github", "gitlab")),
        ("trigger_workflow", ("github", "gitlab")),
        ("retry_job", ("github", "gitlab")),
        ("cancel_pipeline", ("github", "gitlab")),
        ("list_artifacts", ("github", "gitlab")),
        ("get_artifact", ("github", "gitlab")),
        ("get_test_results", ("github", "gitlab")),
    ),
    tools=(
        (1040, "get_job_logs", "app.tools.connectors.ci_logs:GetCiJobLogsTool"),
        (1041, "get_pipeline_logs", "app.tools.connectors.ci_logs:GetCiPipelineLogsTool"),
        (1042, "trigger_workflow", "app.tools.connectors.ci_artifacts:TriggerCiWorkflowTool"),
        (1043, "retry_job", "app.tools.connectors.ci_artifacts:RetryCiJobTool"),
        (1044, "cancel_pipeline", "app.tools.connectors.ci_artifacts:CancelCiPipelineTool"),
        (1045, "list_artifacts", "app.tools.connectors.ci_artifacts:ListCiArtifactsTool"),
        (1046, "get_artifact", "app.tools.connectors.ci_artifacts:GetCiArtifactTool"),
        (1047, "get_test_results", "app.tools.connectors.ci_logs:GetCiTestResultsTool"),
    ),
)
