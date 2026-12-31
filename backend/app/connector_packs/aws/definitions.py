"""Ordered tool schemas contributed by this provider."""

from . import schemas_drift, schemas_operations, schemas_resources, schemas_topology, schemas_waf

DEFINITIONS = {}
ORDERED = (
    schemas_operations.ORDERED + schemas_drift.ORDERED + schemas_topology.ORDERED
    + schemas_resources.ORDERED + schemas_waf.ORDERED
)
