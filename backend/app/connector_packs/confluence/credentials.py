"""Supported authentication fields."""

from app.services.connector_auth.credential_modes import credentials


def fields():
    return credentials("confluence")
