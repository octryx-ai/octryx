"""Address of the source-control descriptors that installed packs own."""

from ._owned import owned

__getattr__ = owned
