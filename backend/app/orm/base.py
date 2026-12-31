"""The one declarative base: its registry and metadata hold every mapped table of the platform."""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


__all__ = ["Base"]
