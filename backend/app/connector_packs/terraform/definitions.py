"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {"workspace": {
    "workspace_select": {
        "type": "function",
        "function": {
            "name": "workspace_select",
            "description": "Select a terraform or opentofu workspace and optionally create it if missing",
            "parameters": {
                "type": "object",
                "properties": {
                    "workspace": {"type": "string"},
                    "create_if_missing": {"type": "boolean"},
                    "timeout_sec": {"type": "integer"},
                },
            },
            "required": ["workspace"],
        },
    },
}}

ORDERED = (
    ("infrastructure", 19, {
        "plan": {
            "type": "function",
            "function": {
                "name": "plan",
                "description": "Run terraform or opentofu plan and return a reusable plan file plus change summary",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "workspace": {"type": "string"},
                        "plan_file": {"type": "string"},
                        "var_file": {"type": "string"},
                        "destroy": {"type": "boolean"},
                        "timeout_sec": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("infrastructure", 20, {
        "apply": {
            "type": "function",
            "function": {
                "name": "apply",
                "description": "Run terraform or opentofu apply behind an approval gate",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "workspace": {"type": "string"},
                        "plan_file": {"type": "string"},
                        "var_file": {"type": "string"},
                        "timeout_sec": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("infrastructure", 21, {
        "show_state": {
            "type": "function",
            "function": {
                "name": "show_state",
                "description": "Show current terraform or opentofu state",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "workspace": {"type": "string"},
                        "timeout_sec": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("infrastructure", 22, {
        "list_resources": {
            "type": "function",
            "function": {
                "name": "list_resources",
                "description": "List resources from terraform or opentofu state",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "workspace": {"type": "string"},
                        "timeout_sec": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("infrastructure", 23, {
        "get_output": {
            "type": "function",
            "function": {
                "name": "get_output",
                "description": "Read terraform or opentofu outputs",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "workspace": {"type": "string"},
                        "name": {"type": "string"},
                        "timeout_sec": {"type": "integer"},
                    },
                },
            },
        },
    }),
)
