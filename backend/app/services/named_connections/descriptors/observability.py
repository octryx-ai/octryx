"""Address of the monitoring descriptors that installed packs own."""

from ._owned import owned

__getattr__ = owned
