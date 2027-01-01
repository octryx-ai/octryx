"""Loki: one named connection per instance."""

from app.services.named_connections.instance_unit import instance_descriptor

DESCRIPTOR = instance_descriptor("loki", "loki_url")
