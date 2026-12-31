"""Tool schema blocks."""

ORDERED = (
    (
        "connectors",
        7,
        {
            "aws_topology_diff": {
                "type": "function",
                "function": {
                    "name": "aws_topology_diff",
                    "description": (
                        "Compare AWS topology snapshots and report added, removed and changed nodes and edges with "
                        "severity, service grouping and evidence. If candidate_snapshot is omitted, a "
                        "current snapshot is "
                        "collected with aws_topology_snapshot."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "baseline_snapshot": {
                                "type": "object",
                                "description": "Required baseline aws_topology_snapshot output.",
                            },
                            "candidate_snapshot": {
                                "type": "object",
                                "description": "Optional candidate aws_topology_snapshot output.",
                            },
                            "snapshot_params": {
                                "type": "object",
                                "description": ("Optional aws_topology_snapshot params when "
                                    "candidate_snapshot is omitted."),
                            },
                        },
                        "required": ["baseline_snapshot"],
                    },
                },
            },
        },
    ),
    (
        "connectors",
        8,
        {
            "aws_runtime_vs_iac_drift": {
                "type": "function",
                "function": {
                    "name": "aws_runtime_vs_iac_drift",
                    "description": (
                        "Compare expected IaC topology against live AWS runtime topology and report missing, unmanaged "
                        "and changed resources or relationships with severity and evidence."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "iac_snapshot": {
                                "type": "object",
                                "description": "Expected IaC topology in aws_topology_snapshot-compatible shape.",
                            },
                            "iac_resources": {
                                "type": "array",
                                "items": {"type": "object"},
                                "description": ("Simplified expected IaC resources when a full topology "
                                    "snapshot is absent."),
                            },
                            "runtime_snapshot": {
                                "type": "object",
                                "description": "Optional live/runtime topology snapshot. If omitted, one is collected.",
                            },
                            "snapshot_params": {
                                "type": "object",
                                "description": ("Optional aws_topology_snapshot params used when "
                                    "runtime_snapshot is omitted."),
                            },
                        },
                    },
                },
            },
        },
    ),
)
