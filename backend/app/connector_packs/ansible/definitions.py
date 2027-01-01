"""Ordered tool schemas contributed by this provider."""

DEFINITIONS = {}

ORDERED = (
    ("infrastructure", 5, {
        "list_inventory": {
            "type": "function",
            "function": {
                "name": "list_inventory",
                "description": "List Ansible inventory groups and hosts",
                "parameters": {"type": "object", "properties": {"timeout_sec": {"type": "integer"}}},
            },
        },
    }),
    ("infrastructure", 6, {
        "get_facts": {
            "type": "function",
            "function": {
                "name": "get_facts",
                "description": "Gather Ansible facts for an allowed host pattern",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "host_pattern": {"type": "string"},
                        "limit": {"type": "string"},
                        "timeout_sec": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("infrastructure", 7, {
        "run_playbook": {
            "type": "function",
            "function": {
                "name": "run_playbook",
                "description": "Run an Ansible playbook with approval gating",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "playbook": {"type": "string"},
                        "host_pattern": {"type": "string"},
                        "limit": {"type": "string"},
                        "extra_vars": {"type": "object"},
                        "tags": {"type": "array", "items": {"type": "string"}},
                        "timeout_sec": {"type": "integer"},
                    },
                    "required": ["playbook"],
                },
            },
        },
    }),
    ("infrastructure", 8, {
        "check_mode": {
            "type": "function",
            "function": {
                "name": "check_mode",
                "description": "Run an Ansible playbook in check mode (dry-run)",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "playbook": {"type": "string"},
                        "host_pattern": {"type": "string"},
                        "limit": {"type": "string"},
                        "extra_vars": {"type": "object"},
                        "tags": {"type": "array", "items": {"type": "string"}},
                        "timeout_sec": {"type": "integer"},
                    },
                    "required": ["playbook"],
                },
            },
        },
    }),
    ("infrastructure", 9, {
        "get_job_output": {
            "type": "function",
            "function": {
                "name": "get_job_output",
                "description": "Get stored output for a previous Ansible job run",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "job_id": {"type": "string"},
                    },
                    "required": ["job_id"],
                },
            },
        },
    }),
)
