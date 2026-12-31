SUMMARY_TOOLS = {"observability": ("query_prometheus",)}

SATISFIES = {"observability": ("query_prometheus",)}

SUMMARY_DOMAINS = {"query_prometheus": ("observability",)}

CONFIG_KEYS = {"prometheus": ("prometheus_url",)}

LABELS = {'prometheus': 'Prometheus'}

FAMILIES = {'query_prometheus': 'metrics'}

BREAKER_TERMS = (6, ('prometheus',))
