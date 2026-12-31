"""Provider activation and tool policy metadata."""

CONFIG_KEYS = {"snyk": ("snyk_url", "snyk_token", "snyk_org_id", "snyk_allowed_projects", "snyk_web_url")}

OWNERS = {"get_fix_advice": "snyk", "get_severity": "snyk", "list_vulnerabilities": "snyk"}

SHARED_TOOLS = ("get_fix_advice", "get_severity", "list_vulnerabilities")
