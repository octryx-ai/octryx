"""Address of the cloud account descriptors that installed packs own."""

from ._owned import owned

__getattr__ = owned
