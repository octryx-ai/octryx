"""Source Sync: connectors feed the governed evidence ledger (see ``contract.py``)."""

from app.connector_registry import provider_paths

__path__.extend(provider_paths(__name__))
