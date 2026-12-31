"""Grafana: one named connection per instance."""

from app.services.named_connections.instance_unit import instance_descriptor

DESCRIPTOR = instance_descriptor("grafana", "grafana_url", "grafana_token")
