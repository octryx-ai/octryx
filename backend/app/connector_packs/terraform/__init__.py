"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.groups", "tool_groups"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="terraform",
    label="Terraform / OpenTofu",
    connection_test="app.services.connector_test_service:test_terraform_connection",
    order=24,
    preset="app.connector_packs.terraform.settings:PRESET",
    tools=(
        (1082, "plan", "app.tools.connectors.terraform:TerraformPlanTool"),
        (1083, "apply", "app.tools.connectors.terraform:TerraformApplyTool"),
        (1084, "show_state", "app.tools.connectors.terraform:TerraformShowStateTool"),
        (1085, "list_resources", "app.tools.connectors.terraform:TerraformListResourcesTool"),
        (1086, "get_output", "app.tools.connectors.terraform:TerraformGetOutputTool"),
        (1087, "workspace_select", "app.tools.connectors.terraform:TerraformWorkspaceSelectTool"),
    ),
)
