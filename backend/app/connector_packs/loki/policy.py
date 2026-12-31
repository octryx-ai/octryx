SUMMARY_TOOLS = {"observability": ("query_loki",)}

SATISFIES = {"observability": ("query_loki",)}

SUMMARY_DOMAINS = {"query_loki": ("observability",)}

CONFIG_KEYS = {"loki": ("loki_url",)}

LABELS = {'loki': 'Loki'}

FAMILIES = {'query_loki': 'logs'}

BREAKER_TERMS = (7, ('loki',))
