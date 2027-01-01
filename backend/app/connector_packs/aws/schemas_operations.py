"""Tool schema blocks."""

ORDERED = (
    (
        "connectors",
        1,
        {
            "list_aws_eks_clusters": {
                "type": "function",
                "function": {
                    "name": "list_aws_eks_clusters",
                    "description": "List EKS clusters in the configured AWS account and region",
                    "parameters": {"type": "object", "properties": {}},
                },
            },
        },
    ),
    (
        "connectors",
        2,
        {
            "aws_read_operation": {
                "type": "function",
                "function": {
                    "name": "aws_read_operation",
                    "description": (
                        "Run a constrained read-only AWS CLI operation using runtime IRSA credentials. "
                        "Use for broad AWS inspection across services. Secret-value reads and mutating "
                        "actions are blocked."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "service": {
                                "type": "string",
                                "description": ("AWS CLI service name, for example eks, rds, elbv2, logs, "
                                    "cloudwatch, sts"),
                            },
                            "operation": {
                                "type": "string",
                                "description": "AWS CLI operation, for example describe-cluster or filter-log-events",
                            },
                            "arguments": {
                                "description": ("CLI arguments as an object with snake_case/kebab-case keys, "
                                    "or an argv array"),
                                "oneOf": [
                                    {"type": "object"},
                                    {"type": "array", "items": {"type": "string"}},
                                ],
                            },
                            "timeout_seconds": {"type": "integer"},
                            "max_items": {"type": "integer"},
                        },
                        "required": ["service", "operation"],
                    },
                },
            },
        },
    ),
    (
        "connectors",
        3,
        {
            "aws_action_operation": {
                "type": "function",
                "function": {
                    "name": "aws_action_operation",
                    "description": (
                        "Run an explicitly allowed AWS mutating operation using runtime IRSA credentials "
                        "after approval. "
                        "Default allowed action is codepipeline:start-pipeline-execution."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "service": {"type": "string", "description": "AWS CLI service name"},
                            "operation": {"type": "string", "description": "AWS CLI operation name"},
                            "arguments": {
                                "description": ("CLI arguments as an object with snake_case/kebab-case keys, "
                                    "or an argv array"),
                                "oneOf": [
                                    {"type": "object"},
                                    {"type": "array", "items": {"type": "string"}},
                                ],
                            },
                            "reason": {"type": "string"},
                            "timeout_seconds": {"type": "integer"},
                            "max_items": {"type": "integer"},
                        },
                        "required": ["service", "operation"],
                    },
                },
            },
        },
    ),
    (
        "connectors",
        4,
        {
            "aws_config_query": {
                "type": "function",
                "function": {
                    "name": "aws_config_query",
                    "description": (
                        "Run a bounded, read-only AWS Config advanced query for normalized inventory and governance "
                        "evidence. Prefer templates unless a precise SELECT query is needed."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "template": {
                                "type": "string",
                                "description": (
                                    "Optional template: resource_inventory, ec2_network_inventory, rds_inventory, "
                                    "s3_inventory or tag_coverage."
                                ),
                            },
                            "query": {
                                "type": "string",
                                "description": ("Optional custom AWS Config SELECT expression. Mutating "
                                    "statements are blocked."),
                            },
                            "limit": {
                                "type": "integer",
                                "description": "Maximum result rows returned by AWS Config, capped server-side.",
                            },
                            "next_token": {
                                "type": "string",
                                "description": "Optional AWS Config pagination token from a previous result.",
                            },
                        },
                    },
                },
            },
        },
    ),
    (
        "connectors",
        5,
        {
            "aws_cost_topology_report": {
                "type": "function",
                "function": {
                    "name": "aws_cost_topology_report",
                    "description": (
                        "Map AWS Cost Explorer service and tag costs onto known topology services without claiming "
                        "unsupported resource-level attribution."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "start": {
                                "type": "string",
                                "description": "Inclusive Cost Explorer start date YYYY-MM-DD.",
                            },
                            "end": {"type": "string", "description": "Exclusive Cost Explorer end date YYYY-MM-DD."},
                            "granularity": {"type": "string", "description": "MONTHLY, DAILY or HOURLY."},
                            "metric": {"type": "string", "description": "Cost Explorer metric, default UnblendedCost."},
                            "topology_snapshot": {
                                "type": "object",
                                "description": "Optional aws_topology_snapshot output for service-to-node mapping.",
                            },
                            "collect_topology": {
                                "type": "boolean",
                                "description": "Collect a current topology snapshot when topology_snapshot is omitted.",
                            },
                            "snapshot_params": {
                                "type": "object",
                                "description": ("Optional aws_topology_snapshot params used when "
                                    "collect_topology is true."),
                            },
                            "tag_keys": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Optional Cost Explorer TAG groupings to include, capped server-side.",
                            },
                        },
                    },
                },
            },
        },
    ),
    (
        "connectors",
        6,
        {
            "aws_topology_snapshot": {
                "type": "function",
                "function": {
                    "name": "aws_topology_snapshot",
                    "description": (
                        "Return a bounded, read-only, diagram-ready AWS topology graph with nodes, edges, evidence and "
                        "warnings. WHEN: always call this FIRST for AWS architecture/topology diagrams or broad AWS "
                        "platform overviews — its diagram_brief is the only valid relationship evidence for "
                        "create_diagram. WHEN NOT: do not draw AWS diagrams from memory or prose without this "
                        "snapshot, and do not use it for non-AWS diagrams."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "services": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": (
                                    "OMIT for full default coverage (recommended - includes networking, compute, data, "
                                    "DNS, and event services). Set only when the user explicitly restricts "
                                    "the scope to "
                                    "specific services (e.g. ['ec2', 'rds'])."
                                ),
                            },
                            "regions": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": (
                                    "Optional AWS regions to inspect (max 4, e.g. ['eu-central-1', 'eu-west-1']). "
                                    "Defaults to the configured region; set only when the user asks for other regions."
                                ),
                            },
                            "max_items": {
                                "type": "integer",
                                "description": "Maximum items to inspect per AWS API result, capped server-side.",
                            },
                            "max_nodes": {
                                "type": "integer",
                                "description": "Maximum topology nodes returned, capped server-side.",
                            },
                            "waf_scope": {
                                "type": "string",
                                "description": "WAFv2 scope for Web ACL discovery: REGIONAL or CLOUDFRONT.",
                            },
                            "diagram_brief": {
                                "type": "boolean",
                                "description": (
                                    "Include a compact model-facing node and edge brief for draw.io topology diagrams."
                                ),
                            },
                            "diagram_detail": {
                                "type": "string",
                                "enum": ["compact", "full"],
                                "description": (
                                    "Diagram brief size. Use compact for small views and full when the user asks for a "
                                    "full or complete topology overview."
                                ),
                            },
                        },
                    },
                },
            },
        },
    ),
)
