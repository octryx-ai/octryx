"""Tool schema blocks."""

ORDERED = (
    (
        "connectors",
        33,
        {
            "list_aws_waf_web_acls": {
                "type": "function",
                "function": {
                    "name": "list_aws_waf_web_acls",
                    "description": "List WAFv2 Web ACLs in the configured AWS account/region",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "scope": {"type": "string", "description": "REGIONAL or CLOUDFRONT"},
                            "limit": {"type": "integer"},
                        },
                    },
                },
            },
        },
    ),
    (
        "connectors",
        34,
        {
            "get_aws_waf_web_acl": {
                "type": "function",
                "function": {
                    "name": "get_aws_waf_web_acl",
                    "description": "Get details of a WAFv2 Web ACL including rules",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "id": {"type": "string"},
                            "scope": {"type": "string", "description": "REGIONAL or CLOUDFRONT"},
                        },
                        "required": ["name", "id"],
                    },
                },
            },
        },
    ),
)
