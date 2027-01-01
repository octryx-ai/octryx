"""Provider activation and tool policy metadata."""

ALIASES = {"newrelic": ("new-relic", "new_relic", "newrelic")}

CONFIG_KEYS = {"newrelic": ("newrelic_url", "newrelic_api_key", "newrelic_account_id", "newrelic_web_url")}

MEMBERS = {"newrelic_splunk_alerts": ("newrelic", "splunk")}

OWNERS = {"get_apm_data": "newrelic", "nrql_query": "newrelic", "get_alerts": "newrelic_splunk_alerts"}

SHARED_TOOLS = ("get_apm_data", "nrql_query", "get_alerts")
