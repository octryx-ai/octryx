"""Tool schema blocks."""

ORDERED = (
    ("connectors", 9, {
        "aws_security_posture_summary": {
            "type": "function",
            "function": {
                "name": "aws_security_posture_summary",
                "description": (
                    "Summarize AWS security posture from topology evidence, including public ingress, internet-facing "
                    "endpoints, tag governance gaps and collection coverage gaps."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "topology_snapshot": {
                            "type": "object",
                            "description": "Optional aws_topology_snapshot output. If omitted, one is collected.",
                        },
                        "snapshot_params": {
                            "type": "object",
                            "description": "Optional aws_topology_snapshot params when topology_snapshot is omitted.",
                        },
                    },
                },
            },
        },
    }),
    ("connectors", 10, {
        "aws_network_path_analyzer": {
            "type": "function",
            "function": {
                "name": "aws_network_path_analyzer",
                "description": (
                    "Analyze static AWS topology relationships between two nodes without sending active network "
                    "traffic. Use for explainable reachability and exposure investigations."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "topology_snapshot": {
                            "type": "object",
                            "description": "Optional aws_topology_snapshot output. If omitted, one is collected.",
                        },
                        "source_node_id": {"type": "string", "description": "Topology node id for source."},
                        "target_node_id": {"type": "string", "description": "Topology node id for target."},
                        "source_label": {"type": "string", "description": "Source label fallback when id is unknown."},
                        "target_label": {"type": "string", "description": "Target label fallback when id is unknown."},
                        "max_depth": {"type": "integer", "description": "Maximum relationship hops to inspect."},
                        "snapshot_params": {
                            "type": "object",
                            "description": "Optional aws_topology_snapshot params when topology_snapshot is omitted.",
                        },
                    },
                },
            },
        },
    }),
    ("connectors", 11, {
        "aws_exposure_map": {
            "type": "function",
            "function": {
                "name": "aws_exposure_map",
                "description": (
                    "Build a visualizable AWS public exposure map from topology evidence, including public ingress "
                    "rules and internet-facing runtime nodes."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "topology_snapshot": {
                            "type": "object",
                            "description": "Optional aws_topology_snapshot output. If omitted, one is collected.",
                        },
                        "snapshot_params": {
                            "type": "object",
                            "description": "Optional aws_topology_snapshot params when topology_snapshot is omitted.",
                        },
                    },
                },
            },
        },
    }),
    ("connectors", 12, {
        "aws_deployment_timeline": {
            "type": "function",
            "function": {
                "name": "aws_deployment_timeline",
                "description": (
                    "Produce a bounded chronological deployment evidence timeline from AWS deployment sources. "
                    "The first slice uses read-only CodePipeline execution history."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "pipeline_names": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Optional CodePipeline names. If omitted, pipelines are listed first.",
                        },
                        "max_executions_per_pipeline": {
                            "type": "integer",
                            "description": "Maximum executions per pipeline, capped server-side.",
                        },
                    },
                },
            },
        },
    }),
    ("connectors", 13, {
        "aws_incident_evidence_bundle": {
            "type": "function",
            "function": {
                "name": "aws_incident_evidence_bundle",
                "description": (
                    "Package selected AWS investigation evidence into an audit-ready structured bundle with basic "
                    "secret redaction."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "incident_id": {"type": "string"},
                        "title": {"type": "string"},
                        "severity": {"type": "string"},
                        "topology_snapshot": {"type": "object"},
                        "security_posture": {"type": "object"},
                        "exposure_map": {"type": "object"},
                        "deployment_timeline": {"type": "object"},
                        "cost_report": {"type": "object"},
                        "additional_evidence": {"type": "array", "items": {"type": "object"}},
                        "collect_missing": {
                            "type": "boolean",
                            "description": "Collect missing standard AWS evidence sections before bundling.",
                        },
                        "snapshot_params": {
                            "type": "object",
                            "description": "Optional aws_topology_snapshot params when collect_missing is true.",
                        },
                        "timeline_params": {
                            "type": "object",
                            "description": "Optional aws_deployment_timeline params when collect_missing is true.",
                        },
                    },
                },
            },
        },
    }),
    ("connectors", 14, {
        "aws_well_architected_assessment": {
            "type": "function",
            "function": {
                "name": "aws_well_architected_assessment",
                "description": (
                    "Evaluate AWS evidence against internal Well-Architected-style pillars without creating or "
                    "modifying AWS Well-Architected workloads."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "topology_snapshot": {"type": "object"},
                        "security_posture": {"type": "object"},
                        "exposure_map": {"type": "object"},
                        "cost_report": {"type": "object"},
                        "deployment_timeline": {"type": "object"},
                        "collect_missing": {"type": "boolean"},
                        "snapshot_params": {"type": "object"},
                        "cost_params": {"type": "object"},
                    },
                },
            },
        },
    }),
    ("connectors", 15, {
        "aws_trusted_advisor_summary": {
            "type": "function",
            "function": {
                "name": "aws_trusted_advisor_summary",
                "description": (
                    "Summarize AWS Trusted Advisor checks and optional check results when AWS Support API access is "
                    "available."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "check_ids": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Optional Trusted Advisor check ids for result lookup.",
                        },
                        "include_results": {
                            "type": "boolean",
                            "description": "Fetch check results in addition to check metadata, capped server-side.",
                        },
                        "max_results": {"type": "integer", "description": "Maximum check results to fetch."},
                        "language": {"type": "string", "description": "Trusted Advisor language, default en."},
                    },
                },
            },
        },
    }),
    ("connectors", 16, {
        "list_aws_cloudwatch_alarms": {
            "type": "function",
            "function": {
                "name": "list_aws_cloudwatch_alarms",
                "description": "List CloudWatch alarms in the configured AWS account and region",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
    }),
    ("connectors", 17, {
        "list_aws_ec2_instances": {
            "type": "function",
            "function": {
                "name": "list_aws_ec2_instances",
                "description": "List EC2 instances",
                "parameters": {"type": "object", "properties": {"limit": {"type": "integer"}}},
            },
        },
    }),
    ("connectors", 18, {
        "start_aws_ec2_instances": {
            "type": "function",
            "function": {
                "name": "start_aws_ec2_instances",
                "description": "Start EC2 instances with approval",
                "parameters": {
                    "type": "object",
                    "properties": {"instance_ids": {"type": "array", "items": {"type": "string"}}},
                    "required": ["instance_ids"],
                },
            },
        },
    }),
)
