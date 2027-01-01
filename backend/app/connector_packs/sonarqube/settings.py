PRESET = {
    "label": "SonarQube",
    "description": "SonarQube API access for project metrics, issues and quality gates.",
    "fields": ["sonarqube_url", "sonarqube_token", "sonarqube_allowed_projects"],
    "secret_fields": ["sonarqube_token"],
    "tools": [
        {"name": "get_project_metrics", "description": "Get SonarQube project metrics"},
        {"name": "list_issues", "description": "List SonarQube issues"},
        {"name": "get_quality_gate", "description": "Get SonarQube quality gate status"},
    ],
    "example": {
        "sonarqube_url": "https://sonarqube.example.com",
        "sonarqube_token": "sonarqube-token",
        "sonarqube_allowed_projects": ["sample-api"],
    },
}
