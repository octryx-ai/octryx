"""The built-in detectors' ids and the languages named-entity recognition offers, each with its spaCy model."""

from __future__ import annotations

DETECTOR_IBAN = "iban"
DETECTOR_EMAIL = "email"
DETECTOR_PHONE = "phone"
DETECTOR_SECRETS = "secrets"
DETECTOR_CREDENTIAL_ASSIGNMENT = "credential_assignment"
DETECTOR_INTERNAL_IP = "internal_ip"
DETECTOR_PROMPT_INJECTION = "prompt_injection"
DETECTOR_PERSON_NAME = "person_name"
DETECTOR_LOCATION = "location"

NER_MODELS = {"en": "en_core_web_md", "de": "de_core_news_md"}


__all__ = [
    "DETECTOR_CREDENTIAL_ASSIGNMENT",
    "DETECTOR_EMAIL",
    "DETECTOR_IBAN",
    "DETECTOR_INTERNAL_IP",
    "DETECTOR_LOCATION",
    "DETECTOR_PERSON_NAME",
    "DETECTOR_PHONE",
    "DETECTOR_PROMPT_INJECTION",
    "DETECTOR_SECRETS",
    "NER_MODELS",
]
