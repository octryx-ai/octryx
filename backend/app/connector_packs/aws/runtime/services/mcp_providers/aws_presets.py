"""The remote MCP servers of AWS an administrator can register."""

PRESETS = {
    "aws-knowledge": {
        "slug": "aws-knowledge",
        "name": "AWS Knowledge MCP",
        "vendor": "AWS",
        "description": "Official AWS remote MCP server for AWS knowledge lookups.",
        "source_url": "https://github.com/awslabs/mcp/tree/main/src/aws-knowledge-mcp-server",
        "transport": "streamable-http",
        "url": "https://knowledge-mcp.global.api.aws",
        "auto_start": True,
        "default_name": "aws-knowledge-mcp-server",
        "fields": [],
    },
}
