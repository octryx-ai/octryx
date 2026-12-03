"""Named-entity detectors (person names, places) through Presidio and one spaCy model per language, opt-in only."""

from __future__ import annotations

import importlib.util
import logging
import os
import threading
import time
from typing import Any

from .findings import Finding
from .vocabulary import CATEGORY_PII, CONFIDENCE_MEDIUM, DETECTOR_LOCATION, DETECTOR_PERSON_NAME

MODELS = {"en": "en_core_web_md", "de": "de_core_news_md"}
# The instance's opt-in: the languages whose model it loads (``de,en``); unset, no model is loaded and none is offered.
LANGUAGES_ENV = "OCTRYX_NER_LANGUAGES"
ENTITIES = {"PERSON": DETECTOR_PERSON_NAME, "LOCATION": DETECTOR_LOCATION}
SCORE_THRESHOLD = 0.5
# About 40 ms per KB and language on the measured sample: this many characters per language fit the deadline with room.
MAX_SEGMENT_CHARS = 64_000
SEGMENT_DEADLINE_S = 3.0
_LABELS = {"PER": "PERSON", "PERSON": "PERSON", "LOC": "LOCATION", "GPE": "LOCATION", "FAC": "LOCATION"}
_IGNORED = ["ORG", "MISC", "NORP", "DATE", "TIME", "CARDINAL", "EVENT", "LANGUAGE", "LAW", "MONEY", "ORDINAL",
            "PERCENT", "PRODUCT", "QUANTITY", "WORK_OF_ART"]
_engines: dict[str, Any] = {}
# A model that failed to load is not loaded again: every later segment fails fast, and the language is not offered.
_failed: set[str] = set()
_engines_lock = threading.Lock()
logger = logging.getLogger(__name__)


class NerUnfinishedError(Exception):
    pass


def installed_languages() -> tuple[str, ...]:
    enabled = [code.strip() for code in os.environ.get(LANGUAGES_ENV, "").split(",")]
    if not any(enabled) or importlib.util.find_spec("presidio_analyzer") is None:
        return ()
    return tuple(lang for lang, model in MODELS.items()
                 if lang in enabled and lang not in _failed and importlib.util.find_spec(model) is not None)


def warm() -> tuple[str, ...]:
    for lang in installed_languages():
        _engine(lang)
    return installed_languages()


def _build(lang: str) -> Any:
    from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
    from presidio_analyzer.nlp_engine import NlpEngineProvider
    from presidio_analyzer.predefined_recognizers import SpacyRecognizer

    config = {"nlp_engine_name": "spacy", "models": [{"lang_code": lang, "model_name": MODELS[lang]}],
              "ner_model_configuration": {"model_to_presidio_entity_mapping": _LABELS, "labels_to_ignore": _IGNORED}}
    nlp = NlpEngineProvider(nlp_configuration=config).create_engine()
    # Only the model's own entities: the pattern recognisers would duplicate the platform's regex detectors.
    registry = RecognizerRegistry(supported_languages=[lang])
    registry.add_recognizer(SpacyRecognizer(supported_language=lang, supported_entities=list(ENTITIES)))
    return AnalyzerEngine(nlp_engine=nlp, registry=registry, supported_languages=[lang])


def _engine(lang: str) -> Any:
    with _engines_lock:
        if lang not in _engines:
            if lang not in installed_languages():
                raise NerUnfinishedError(f"no named-entity model for {lang}")
            try:
                _engines[lang] = _build(lang)
            except Exception as exc:  # any load failure is the same unfinished pass, logged once, never retried
                _failed.add(lang)
                logger.warning("named-entity model failed to load",
                               extra={"language": lang, "error": type(exc).__name__})
                raise NerUnfinishedError(f"the {lang} named-entity model failed to load") from exc
        return _engines[lang]


def find_ner(text: str, languages: tuple[str, ...], enabled: frozenset[str]) -> list[Finding]:
    wanted = sorted(entity for entity, detector in ENTITIES.items() if detector in enabled)
    if not wanted or not text.strip():
        return []
    if not languages or len(text) * len(languages) > MAX_SEGMENT_CHARS:
        raise NerUnfinishedError("segment outside the named-entity budget")
    # Loading a model takes seconds once per process; the deadline measures the detection only.
    engines = [(lang, _engine(lang)) for lang in languages]
    started = time.perf_counter()
    found: list[Finding] = []
    try:
        for lang, engine in engines:
            for result in engine.analyze(text, language=lang, entities=wanted, score_threshold=SCORE_THRESHOLD):
                detector = ENTITIES.get(result.entity_type)
                if detector is not None:
                    found.append(Finding(detector, CATEGORY_PII, CONFIDENCE_MEDIUM, result.start, result.end))
    except Exception as exc:  # a failing analysis leaves the segment unread: unfinished, never passed
        raise NerUnfinishedError("the named-entity pass failed") from exc
    if time.perf_counter() - started > SEGMENT_DEADLINE_S:
        raise NerUnfinishedError("named-entity pass over its deadline")
    return found


__all__ = ["ENTITIES", "LANGUAGES_ENV", "MODELS", "NerUnfinishedError", "find_ner", "installed_languages", "warm"]
