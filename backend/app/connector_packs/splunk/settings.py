PRESET = {
    "label": "Splunk",
    "description": "Native Splunk connector for SPL searches, saved searches, alerts and index statistics.",
    "fields": [
        "splunk_url",
        "splunk_token",
        "splunk_username",
        "splunk_password",
        "splunk_allowed_indexes",
    ],
    "secret_fields": ["splunk_token", "splunk_password"],
    "tools": [
        {"name": "search_logs", "description": "Run a Splunk SPL search"},
        {"name": "get_saved_searches", "description": "List Splunk saved searches"},
        {"name": "get_alerts", "description": "List Splunk alerting searches"},
        {"name": "get_index_stats", "description": "Get Splunk index statistics"},
    ],
    "example": {
        "splunk_url": "https://splunk.example.com:8089",
        "splunk_token": "splunk-token",
        "splunk_allowed_indexes": ["sample_prod", "sample_audit"],
    },
}
