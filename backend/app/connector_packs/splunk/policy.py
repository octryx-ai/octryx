"""Provider activation and tool policy metadata."""

CONFIG_KEYS = {"splunk": ("splunk_url", "splunk_token", "splunk_username", "splunk_password", "splunk_allowed_indexes")}

OWNERS = {"get_index_stats": "splunk", "get_saved_searches": "splunk", "search_logs": "splunk"}

SHARED_TOOLS = ("get_index_stats", "get_saved_searches", "search_logs")
