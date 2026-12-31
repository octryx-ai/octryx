PRESET = {
    "label": "Snyk",
    "description": "Snyk API endpoint and token for vulnerability and license findings.",
    "fields": ["snyk_url", "snyk_token", "snyk_org_id", "snyk_allowed_projects", "snyk_web_url"],
    "secret_fields": ["snyk_token"],
    "tools": [
        {"name": "list_vulnerabilities", "description": "List Snyk vulnerabilities"},
        {"name": "get_severity", "description": "Get Snyk issue severity"},
        {"name": "get_fix_advice", "description": "Get Snyk remediation advice"},
    ],
    "example": {
        "snyk_url": "https://api.snyk.io",
        "snyk_token": "snyk-api-token",
        "snyk_org_id": "org-123",
        "snyk_allowed_projects": ["sample-api"],
        # The organization page projects open under; optional, enables source links.
        "snyk_web_url": "https://app.snyk.io/org/sample-org",
    },
}
