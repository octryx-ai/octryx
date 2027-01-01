PRESET = {
    "label": "Ansible",
    "description": (
        'Ansible inventory and playbook execution with inventory/facts access and '
        'approval-gated playbook runs.'
    ),
    "fields": [
        "ansible_playbook_root",
        "ansible_inventory_path",
        "ansible_playbook_binary",
        "ansible_inventory_binary",
        "ansible_binary",
        "ansible_allowed_playbooks",
        "ansible_allowed_hosts",
    ],
    "secret_fields": [],
    "tools": [
        {"name": "list_inventory", "description": "List Ansible inventory"},
        {"name": "get_facts", "description": "Gather Ansible facts"},
        {"name": "run_playbook", "description": "Run an Ansible playbook"},
        {"name": "check_mode", "description": "Run an Ansible playbook in dry-run mode"},
        {"name": "get_job_output", "description": "Read stored Ansible job output"},
    ],
    "example": {
        "ansible_playbook_root": "playbooks",
        "ansible_inventory_path": "inventory/hosts.ini",
        "ansible_playbook_binary": "ansible-playbook",
        "ansible_inventory_binary": "ansible-inventory",
        "ansible_binary": "ansible",
        "ansible_allowed_playbooks": ["deploy.yml", "maintenance/restart.yml"],
        "ansible_allowed_hosts": ["web01", "db01"],
    },
}
