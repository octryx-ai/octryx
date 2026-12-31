"""Provider activation and tool policy metadata."""

CONFIG_KEYS = {
    "ansible": (
        "ansible_playbook_root",
        "ansible_inventory_path",
        "ansible_playbook_binary",
        "ansible_inventory_binary",
        "ansible_binary",
        "ansible_allowed_playbooks",
        "ansible_allowed_hosts",
    )
}

OWNERS = {
    "check_mode": "ansible",
    "get_facts": "ansible",
    "get_job_output": "ansible",
    "list_inventory": "ansible",
    "run_playbook": "ansible",
}

SHARED_TOOLS = ("check_mode", "get_facts", "get_job_output", "list_inventory", "run_playbook")

WRITES = ("run_playbook",)

LIST_FIELDS = {"ansible_allowed_hosts": (), "ansible_allowed_playbooks": ()}

LABELS = {'ansible': 'Ansible'}
