"""Provider activation and tool policy metadata."""

CONFIG_KEYS = {
    "terraform": (
        "terraform_root",
        "terraform_binary",
        "terraform_use_opentofu",
        "terraform_workspace",
        "terraform_allowed_workspaces",
        "terraform_var_file",
        "terraform_plugin_cache_dir",
    )
}

OWNERS = {
    "apply": "terraform",
    "get_output": "terraform",
    "list_resources": "terraform",
    "plan": "terraform",
    "show_state": "terraform",
    "workspace_select": "terraform",
}

SHARED_TOOLS = ("apply", "get_output", "list_resources", "plan", "show_state", "workspace_select")

WRITES = ("apply", "workspace_select")

LIST_FIELDS = {"terraform_allowed_workspaces": ()}

LABELS = {'terraform': 'Terraform'}
