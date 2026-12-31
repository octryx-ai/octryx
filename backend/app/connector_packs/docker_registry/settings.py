PRESET = {
    "label": "Docker Registry / Harbor",
    "description": (
        'Container registry connector for repository/tag discovery, Harbor vulnerability data '
        'and approval-gated tag deletion.'
    ),
    "fields": [
        "docker_registry_provider",
        "docker_registry_url",
        "docker_registry_username",
        "docker_registry_password",
        "docker_registry_allowed_repositories",
        "harbor_project",
    ],
    "secret_fields": ["docker_registry_password"],
    "tools": [
        {"name": "list_repositories", "description": "List registry repositories"},
        {"name": "list_tags", "description": "List repository tags"},
        {"name": "get_image_vulnerabilities", "description": "Get Harbor image vulnerabilities"},
        {"name": "delete_tag", "description": "Delete a registry tag"},
    ],
    "example": {
        "docker_registry_provider": "harbor",
        "docker_registry_url": "https://harbor.example.com",
        "docker_registry_username": "robot$octryx",
        "docker_registry_password": "registry-secret",
        "docker_registry_allowed_repositories": ["sample/api"],
        "harbor_project": "sample-app",
    },
}
