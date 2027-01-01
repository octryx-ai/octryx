"""Address of the CI server descriptors that installed packs own."""

from ._owned import owned

__getattr__ = owned
