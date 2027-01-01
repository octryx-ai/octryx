"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("infrastructure", 15, {
        "list_repositories": {
            "type": "function",
            "function": {
                "name": "list_repositories",
                "description": "List repositories from a Docker Registry or Harbor",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "provider": {"type": "string", "description": "Optional override: registry or harbor"},
                        "project": {"type": "string", "description": "Harbor project name"},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("infrastructure", 16, {
        "list_tags": {
            "type": "function",
            "function": {
                "name": "list_tags",
                "description": "List tags for an allowed Docker Registry or Harbor repository",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "repository": {"type": "string"},
                        "repo": {"type": "string", "description": "Alias for repository"},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("infrastructure", 17, {
        "get_image_vulnerabilities": {
            "type": "function",
            "function": {
                "name": "get_image_vulnerabilities",
                "description": "Get image vulnerability information from Harbor",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "project": {"type": "string"},
                        "repository": {"type": "string"},
                        "repo": {"type": "string", "description": "Alias for repository"},
                        "reference": {"type": "string"},
                        "tag": {"type": "string", "description": "Alias for reference"},
                        "digest": {"type": "string", "description": "Alias for reference"},
                    },
                },
            },
        },
    }),
    ("infrastructure", 18, {
        "delete_tag": {
            "type": "function",
            "function": {
                "name": "delete_tag",
                "description": "Delete a tag from an allowed Docker Registry or Harbor repository with approval",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "repository": {"type": "string"},
                        "repo": {"type": "string", "description": "Alias for repository"},
                        "tag": {"type": "string"},
                    },
                    "required": ["tag"],
                },
            },
        },
    }),
)
