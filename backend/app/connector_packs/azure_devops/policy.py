"""Provider activation and tool policy metadata."""

ALIASES = {"azure_devops": ("azure-devops", "azure_devops")}

CONFIG_KEYS = {
    "azure_devops": ("azure_devops_url", "azure_devops_pat", "azure_devops_project", "azure_devops_allowed_projects")
}

OWNERS = {"list_pipelines": "azure_devops", "list_work_items": "azure_devops"}

SHARED_TOOLS = ("list_pipelines", "list_work_items")

FAMILIES = {'list_pipelines': 'ci_deploy'}
