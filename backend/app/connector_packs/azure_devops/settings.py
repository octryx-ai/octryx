PRESET = {
    "label": "Azure DevOps",
    "description": "Azure DevOps connector for Boards work items and Pipelines logs.",
    "fields": [
        "azure_devops_url",
        "azure_devops_pat",
        "azure_devops_project",
        "azure_devops_allowed_projects",
    ],
    "secret_fields": ["azure_devops_pat"],
    "tools": [
        {"name": "list_work_items", "description": "List Azure DevOps work items"},
        {"name": "list_pipelines", "description": "List Azure DevOps pipelines"},
        {"name": "get_pipeline_logs", "description": "Get Azure DevOps pipeline logs"},
    ],
    "example": {
        "azure_devops_url": "https://dev.azure.com/sample-app",
        "azure_devops_pat": "azure-devops-pat",
        "azure_devops_project": "SampleApp",
        "azure_devops_allowed_projects": ["SampleApp"],
    },
}
