from app.connector_packs.settings import KNOWLEDGE_IMPORT_FIELDS, _cloud_tools

PRESET = {
    "label": "AWS",
    "description": "AWS account and role configuration for cloud diagnostics and operations.",
    "fields": [
        "aws_region",
        "aws_account_id",
        "aws_access_key_id",
        "aws_secret_access_key",
        "aws_session_token",
        "aws_role_arn",
        "aws_profile",
        "allow_platform_credentials",
        "aws_allowed_services",
        "aws_web_url",
        *KNOWLEDGE_IMPORT_FIELDS,
    ],
    "secret_fields": ["aws_access_key_id", "aws_secret_access_key", "aws_session_token"],
    "tools": _cloud_tools("aws"),
    "example": {
        "aws_region": "eu-central-1",
        # The account this entry reaches: a call naming this account_id runs on this entry.
        "aws_account_id": "123456789012",
        "aws_access_key_id": "",
        "aws_secret_access_key": "",
        "aws_session_token": "",
        "aws_role_arn": "arn:aws:iam::123456789012:role/OctryxReadOnly",
        "aws_profile": "sample-prod",
        # Admin opt-in: over MCP, use the platform host's AWS credentials when the entry has none of its own.
        "allow_platform_credentials": False,
        "aws_allowed_services": [],
        # The console base for the account's partition and region; optional, enables source links.
        "aws_web_url": "https://eu-central-1.console.aws.amazon.com",
        "knowledge_import_enabled": False,
        "knowledge_import_profile": "aws_topology",
        "knowledge_import_frequency": "hourly",
        "knowledge_import_scope": {
            "services": ["sts", "ec2", "elbv2", "eks", "rds", "lambda", "s3"],
        },
        "knowledge_import_limits": {
            "max_items": 50,
            "max_nodes": 300,
            "detail_node_limit": 50,
            "detail_edge_limit": 100,
        },
        "knowledge_import_retention": {"replace_snapshot": True},
    },
}
