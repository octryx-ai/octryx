PRESET = {
    "label": "System",
    "description": (
        'Workspace, shell, filesystem and local execution tools. Use this connector to expose '
        'capabilities like bash explicitly.'
    ),
    "fields": [],
    "secret_fields": [],
    "tools": [
        {"name": "get_current_time", "description": "Get the current local and UTC time"},
        {"name": "get_system_context", "description": "Inspect runtime environment and available binaries"},
        {"name": "list_workspace_directory", "description": "List files in the local workspace"},
        {"name": "read_workspace_file", "description": "Read a file from the local workspace"},
        {"name": "write_workspace_file", "description": "Write or overwrite a workspace file"},
        {"name": "list_workspace_git_commits", "description": "Read local git commit history"},
        {"name": "get_git_diff", "description": "Inspect local repository diffs"},
        {
            "name": "analyze_workspace_repository",
            "description": "Analyze repository structure and language/build metadata",
        },
        {"name": "run_cli_command", "description": "Run allowlisted CLI commands"},
        {"name": "bash", "description": "Execute shell commands in the workspace"},
    ],
    "example": {},
}
