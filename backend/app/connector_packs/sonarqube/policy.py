"""Provider activation and tool policy metadata."""

CONFIG_KEYS = {"sonarqube": ("sonarqube_url", "sonarqube_token", "sonarqube_allowed_projects")}

OWNERS = {"get_project_metrics": "sonarqube", "get_quality_gate": "sonarqube"}

SHARED_TOOLS = ("get_project_metrics", "get_quality_gate")

LIST_FIELDS = {"sonarqube_allowed_projects": ()}
