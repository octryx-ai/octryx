"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="ansible",
    label="Ansible",
    connection_test="app.services.connector_test_service:test_ansible_connection",
    order=14,
    preset="app.connector_packs.ansible.settings:PRESET",
    tools=(
        (1066, "list_inventory", "app.tools.connectors.ansible:ListAnsibleInventoryTool"),
        (1067, "get_facts", "app.tools.connectors.ansible:GetAnsibleFactsTool"),
        (1068, "run_playbook", "app.tools.connectors.ansible:RunAnsiblePlaybookTool"),
        (1069, "check_mode", "app.tools.connectors.ansible:CheckModeAnsiblePlaybookTool"),
        (1070, "get_job_output", "app.tools.connectors.ansible:GetAnsibleJobOutputTool"),
    ),
)
