"""Provider activation and tool policy metadata."""

ALIASES = {"docker_registry": ("docker-registry", "docker_registry", "harbor")}

CONFIG_KEYS = {
    "docker_registry": (
        "docker_registry_provider",
        "docker_registry_url",
        "docker_registry_username",
        "docker_registry_password",
        "docker_registry_token",
        "docker_registry_allowed_repositories",
        "harbor_project",
    )
}

OWNERS = {
    "delete_tag": "docker_registry",
    "get_image_vulnerabilities": "docker_registry",
    "list_repositories": "docker_registry",
    "list_tags": "docker_registry",
}

SHARED_TOOLS = ("delete_tag", "get_image_vulnerabilities", "list_repositories", "list_tags")

WRITES = ("delete_tag",)

LABELS = {'docker_registry': 'the Docker registry'}
