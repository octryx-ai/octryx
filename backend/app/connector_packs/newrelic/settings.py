PRESET = {
    "label": "New Relic",
    "description": "New Relic observability and APM access for NRQL, alerts and application performance data.",
    "fields": ["newrelic_url", "newrelic_api_key", "newrelic_account_id", "newrelic_web_url"],
    "secret_fields": ["newrelic_api_key"],
    "tools": [
        {"name": "nrql_query", "description": "Run a New Relic NRQL query"},
        {"name": "get_alerts", "description": "Get New Relic alert violations"},
        {"name": "get_apm_data", "description": "Get New Relic APM application data"},
    ],
    "example": {
        "newrelic_url": "https://api.newrelic.com",
        "newrelic_api_key": "newrelic-api-key",
        "newrelic_account_id": 1234567,
        # The alerts UI host incidents open on; optional, enables source links.
        "newrelic_web_url": "https://alerts.newrelic.com",
    },
}
